from datetime import datetime

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.backtesting.engine import BacktestConfig, run_backtest
from app.db.session import get_db
from app.models.backtest import BacktestResult
from app.models.market import MarketBar, Stock

router = APIRouter(prefix="/backtest", tags=["backtesting"])


class BacktestRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    interval: str = "1d"
    start: datetime
    end: datetime
    strategy: str = "sma_crossover"
    initial_capital: float = Field(default=100_000, gt=0)
    transaction_cost_bps: float = Field(default=10, ge=0, le=1000)
    slippage_bps: float = Field(default=5, ge=0, le=1000)
    position_fraction: float = Field(default=1.0, gt=0, le=1)
    fast_window: int = Field(default=20, ge=2, le=200)
    slow_window: int = Field(default=50, ge=3, le=500)


@router.post("")
def create_backtest(request: BacktestRequest, db: Session = Depends(get_db)):
    if request.interval != "1d":
        raise HTTPException(
            422,
            "Phase 8 currently supports daily bars only; intraday annualization requires a separate session-aware configuration.",
        )
    if request.start >= request.end:
        raise HTTPException(422, "start must be earlier than end")
    stock = db.scalar(select(Stock).where(
        Stock.symbol == request.symbol.upper(), Stock.exchange == request.exchange.upper()))
    if stock is None:
        raise HTTPException(404, "Stock not found. Synchronize historical market data first.")
    bars = db.scalars(select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == request.interval,
        MarketBar.timestamp >= request.start, MarketBar.timestamp <= request.end
    ).order_by(MarketBar.timestamp)).all()
    if len(bars) < max(60, request.slow_window + 2):
        raise HTTPException(
            422,
            f"Insufficient bars. Need at least {max(60, request.slow_window + 2)} observations for this configuration.",
        )
    frame = pd.DataFrame([{"timestamp": b.timestamp, "open": float(b.open), "high": float(b.high),
                           "low": float(b.low), "close": float(b.close), "volume": b.volume} for b in bars])
    config = BacktestConfig(
        initial_capital=request.initial_capital,
        transaction_cost_bps=request.transaction_cost_bps,
        slippage_bps=request.slippage_bps,
        position_fraction=request.position_fraction,
        strategy=request.strategy,
        fast_window=request.fast_window,
        slow_window=request.slow_window,
    )
    try:
        result = run_backtest(frame, config)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    record = BacktestResult(
        stock_id=stock.id, symbol=stock.symbol, exchange=stock.exchange,
        interval=request.interval, strategy=request.strategy, request_config=result["config"],
        metrics=result["metrics"], start_timestamp=bars[0].timestamp, end_timestamp=bars[-1].timestamp,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    result.update({
        "backtest_id": record.id, "symbol": stock.symbol, "exchange": stock.exchange,
        "interval": request.interval, "data_provider": bars[-1].provider,
        "data_status": bars[-1].data_status,
        "disclaimer": "Historical simulation only; results do not predict future performance. No orders are executed.",
    })
    return result


@router.get("/history")
def backtest_history(symbol: str | None = None, limit: int = 20, db: Session = Depends(get_db)):
    query = select(BacktestResult).order_by(desc(BacktestResult.created_at)).limit(min(max(limit, 1), 100))
    if symbol:
        query = query.where(BacktestResult.symbol == symbol.upper())
    rows = db.scalars(query).all()
    return {"backtests": [{"id": row.id, "symbol": row.symbol, "exchange": row.exchange,
        "strategy": row.strategy, "interval": row.interval, "metrics": row.metrics,
        "start": row.start_timestamp.isoformat(), "end": row.end_timestamp.isoformat(),
        "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]}
