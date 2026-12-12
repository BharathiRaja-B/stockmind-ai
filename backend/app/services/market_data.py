import math
from datetime import timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.market import MarketBar, Stock
from app.providers.base import MarketDataProvider, MarketDataResult

SUPPORTED_EXCHANGES = {"NSE", "BSE", "NYSE", "NASDAQ"}
SUPPORTED_INTERVALS = {"1d", "1wk", "1mo", "1h", "30m", "15m", "5m", "1m"}


def validate_result(result: MarketDataResult) -> MarketDataResult:
    if result.exchange not in SUPPORTED_EXCHANGES:
        raise ValueError(f"Unsupported exchange: {result.exchange}")
    if result.interval not in SUPPORTED_INTERVALS:
        raise ValueError(f"Unsupported interval: {result.interval}")

    # Timestamp-keyed deduplication; keep the last observation returned by the provider.
    unique = {bar.timestamp: bar for bar in result.bars}
    clean = []
    for bar in sorted(unique.values(), key=lambda item: item.timestamp):
        values = (bar.open, bar.high, bar.low, bar.close)
        if not all(math.isfinite(value) and value > 0 for value in values):
            continue
        if bar.high < max(bar.open, bar.close, bar.low) or bar.low > min(bar.open, bar.close, bar.high):
            continue
        if bar.volume < 0:
            continue
        clean.append(bar)
    if not clean:
        raise ValueError("Provider returned no valid OHLCV observations")
    return MarketDataResult(**{**result.__dict__, "bars": clean})


def sync_history(
    db: Session,
    provider: MarketDataProvider,
    symbol: str,
    exchange: str,
    period: str = "1y",
    interval: str = "1d",
) -> dict:
    result = validate_result(provider.fetch_history(symbol, exchange, period, interval))
    stock = db.scalar(select(Stock).where(Stock.symbol == result.symbol, Stock.exchange == result.exchange))
    if stock is None:
        stock = Stock(
            symbol=result.symbol,
            exchange=result.exchange,
            currency=result.currency,
            data_provider=result.provider,
        )
        db.add(stock)
        db.flush()

    existing_rows = db.scalars(
        select(MarketBar).where(
            MarketBar.stock_id == stock.id, MarketBar.interval == result.interval
        )
    ).all()
    # Normalize timestamps because SQLite may return naive values for timezone-aware columns.
    existing = {
        (row.timestamp.replace(tzinfo=timezone.utc) if row.timestamp.tzinfo is None
         else row.timestamp.astimezone(timezone.utc)): row
        for row in existing_rows
    }
    inserted = 0
    updated = 0
    skipped_existing = 0
    for bar in result.bars:
        normalized_timestamp = (
            bar.timestamp.replace(tzinfo=timezone.utc)
            if bar.timestamp.tzinfo is None else bar.timestamp.astimezone(timezone.utc)
        )
        values = {
            "open": Decimal(str(bar.open)),
            "high": Decimal(str(bar.high)),
            "low": Decimal(str(bar.low)),
            "close": Decimal(str(bar.close)),
            "volume": bar.volume,
            "provider": result.provider,
            "data_status": result.data_status,
        }
        existing_bar = existing.get(normalized_timestamp)
        if existing_bar is None:
            db.add(MarketBar(
                stock_id=stock.id, timestamp=normalized_timestamp, interval=result.interval,
                **values, retrieved_at=result.retrieved_at,
            ))
            inserted += 1
            continue

        changed = any(getattr(existing_bar, key) != value for key, value in values.items())
        if changed:
            for key, value in values.items():
                setattr(existing_bar, key, value)
            updated += 1
        else:
            skipped_existing += 1
        # This is the time we last re-observed the bar, even if its OHLCV did not change.
        existing_bar.retrieved_at = result.retrieved_at
    db.commit()
    return {
        "symbol": result.symbol,
        "exchange": result.exchange,
        "provider": result.provider,
        "data_status": result.data_status,
        "interval": result.interval,
        "received": len(result.bars),
        "inserted": inserted,
        "updated_existing": updated,
        "skipped_existing": skipped_existing,
        "retrieved_at": result.retrieved_at,
    }
