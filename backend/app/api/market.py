from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.market import MarketBar, Stock
from app.providers.yahoo import YahooFinanceProvider
from app.services.market_data import SUPPORTED_EXCHANGES, SUPPORTED_INTERVALS, sync_history

router = APIRouter(prefix="/market", tags=["market-data"])
provider = YahooFinanceProvider()


@router.get("/stocks")
def list_stocks(db: Session = Depends(get_db)) -> list[dict]:
    stocks = db.scalars(select(Stock).order_by(Stock.symbol)).all()
    return [
        {"symbol": item.symbol, "name": item.name, "exchange": item.exchange,
         "currency": item.currency, "provider": item.data_provider}
        for item in stocks
    ]


@router.get("/stocks/{symbol}/history")
def get_history(
    symbol: str,
    exchange: str = Query("NSE", description="NSE, BSE, NYSE or NASDAQ"),
    interval: str = Query("1d"),
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
) -> dict:
    exchange = exchange.upper()
    if exchange not in SUPPORTED_EXCHANGES:
        raise HTTPException(422, f"Unsupported exchange. Choose from {sorted(SUPPORTED_EXCHANGES)}")
    if interval not in SUPPORTED_INTERVALS:
        raise HTTPException(422, f"Unsupported interval. Choose from {sorted(SUPPORTED_INTERVALS)}")
    stock = db.scalar(select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange))
    if stock is None:
        raise HTTPException(404, "Stock not found. Sync historical data first.")

    query = select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == interval
    )
    if start:
        query = query.where(MarketBar.timestamp >= start)
    if end:
        query = query.where(MarketBar.timestamp <= end)
    bars = db.scalars(query.order_by(MarketBar.timestamp.desc()).limit(limit)).all()
    bars.reverse()
    return {
        "symbol": stock.symbol,
        "exchange": stock.exchange,
        "currency": stock.currency,
        "interval": interval,
        "data_status": bars[-1].data_status if bars else None,
        "provider": bars[-1].provider if bars else stock.data_provider,
        "count": len(bars),
        "data": [
            {"timestamp": bar.timestamp, "open": float(bar.open), "high": float(bar.high),
             "low": float(bar.low), "close": float(bar.close), "volume": bar.volume}
            for bar in bars
        ],
    }


@router.post("/sync", status_code=200)
def sync_market_data(
    symbol: str = Query(..., min_length=1, max_length=32),
    exchange: str = Query("NSE"),
    period: str = Query("1y", pattern=r"^(1mo|3mo|6mo|1y|2y|5y|10y|max)$"),
    interval: str = Query("1d"),
    db: Session = Depends(get_db),
) -> dict:
    exchange = exchange.upper()
    if exchange not in SUPPORTED_EXCHANGES:
        raise HTTPException(422, f"Unsupported exchange. Choose from {sorted(SUPPORTED_EXCHANGES)}")
    if interval not in SUPPORTED_INTERVALS:
        raise HTTPException(422, f"Unsupported interval. Choose from {sorted(SUPPORTED_INTERVALS)}")
    try:
        return sync_history(db, provider, symbol, exchange, period, interval)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(502, f"Market data provider request failed: {type(exc).__name__}") from exc


@router.get("/stocks/{symbol}/indicators")
def get_technical_indicators(
    symbol: str,
    exchange: str = Query("NSE"),
    interval: str = Query("1d"),
    limit: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
) -> dict:
    """Return causal technical indicators calculated from stored OHLCV history."""
    import math

    import pandas as pd

    from app.features.indicators import calculate_indicators

    exchange = exchange.upper()
    if exchange not in SUPPORTED_EXCHANGES:
        raise HTTPException(422, f"Unsupported exchange. Choose from {sorted(SUPPORTED_EXCHANGES)}")
    if interval not in SUPPORTED_INTERVALS:
        raise HTTPException(422, f"Unsupported interval. Choose from {sorted(SUPPORTED_INTERVALS)}")
    stock = db.scalar(select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange))
    if stock is None:
        raise HTTPException(404, "Stock not found. Sync historical data first.")

    bars = db.scalars(
        select(MarketBar)
        .where(MarketBar.stock_id == stock.id, MarketBar.interval == interval)
        .order_by(MarketBar.timestamp.desc())
        .limit(limit)
    ).all()
    bars.reverse()
    if not bars:
        raise HTTPException(404, "No stored OHLCV data found. Sync historical data first.")

    source = pd.DataFrame([
        {"timestamp": row.timestamp, "open": float(row.open), "high": float(row.high),
         "low": float(row.low), "close": float(row.close), "volume": row.volume}
        for row in bars
    ])
    try:
        calculated = calculate_indicators(source)
    except ValueError as exc:
        raise HTTPException(422, f"Unable to calculate indicators: {exc}") from exc

    indicator_columns = [column for column in calculated.columns if column not in {
        "timestamp", "open", "high", "low", "close", "volume"
    }]
    records = []
    for _, row in calculated.iterrows():
        values = {}
        for column in indicator_columns:
            value = row[column]
            values[column] = None if pd.isna(value) or not math.isfinite(float(value)) else float(value)
        records.append({"timestamp": row.timestamp.isoformat(), "close": float(row.close), **values})

    last = records[-1]
    available = [name for name in indicator_columns if last[name] is not None]
    return {
        "symbol": stock.symbol,
        "exchange": stock.exchange,
        "interval": interval,
        "count": len(records),
        "data_status": bars[-1].data_status,
        "provider": bars[-1].provider,
        "methodology": "Causal OHLCV indicators; warm-up values are null; no future observations used.",
        "latest": {key: last[key] for key in ("timestamp", "close", *available)},
        "data": records,
    }
