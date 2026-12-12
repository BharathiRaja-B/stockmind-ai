from datetime import datetime, timedelta, timezone

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.market import MarketBar, Stock
from app.models.prediction import StockPrediction
from app.models.signal import TradingSignal
from app.signals.engine import generate_signal

router = APIRouter(prefix="/signals", tags=["research-signals"])


class SignalRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    interval: str = "1d"
    horizon: int = Field(default=5, ge=1, le=252)
    min_risk_reward: float = Field(default=1.5, ge=1.0, le=5.0)


def _bars_frame(bars: list[MarketBar]) -> pd.DataFrame:
    return pd.DataFrame([{"timestamp": b.timestamp, "open": float(b.open), "high": float(b.high),
                          "low": float(b.low), "close": float(b.close), "volume": b.volume} for b in bars])


@router.post("/generate")
def create_signal(request: SignalRequest, db: Session = Depends(get_db)):
    """Generate a research signal from stored OHLCV and a fresh validated forecast."""
    exchange = request.exchange.upper()
    stock = db.scalar(select(Stock).where(Stock.symbol == request.symbol.upper(), Stock.exchange == exchange))
    if stock is None:
        raise HTTPException(404, "Stock not found. Synchronize market history first.")
    bars = db.scalars(select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == request.interval
    ).order_by(MarketBar.timestamp)).all()
    if len(bars) < 220:
        raise HTTPException(422, "At least 220 stored OHLCV observations are required.")

    latest_bar = bars[-1]
    timestamp = latest_bar.timestamp
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    max_age = timedelta(days=7) if request.interval in {"1d", "5d", "1wk", "1mo"} else timedelta(days=1)
    if datetime.now(timezone.utc) - timestamp > max_age:
        raise HTTPException(409, "Stored market data is stale; synchronize data before generating a signal.")
    if latest_bar.data_status not in {"historical", "delayed", "realtime"}:
        raise HTTPException(409, "Market data status is not eligible for signal generation.")

    prediction = db.scalar(select(StockPrediction).where(
        StockPrediction.stock_id == stock.id,
        StockPrediction.interval == request.interval,
        StockPrediction.horizon == request.horizon,
    ).order_by(desc(StockPrediction.created_at)).limit(1))
    if prediction is None:
        raise HTTPException(409, "No forecast exists. Run POST /api/models/predict for this stock and horizon first.")
    prediction_timestamp = prediction.source_timestamp
    if prediction_timestamp.tzinfo is None:
        prediction_timestamp = prediction_timestamp.replace(tzinfo=timezone.utc)
    if prediction_timestamp != timestamp:
        raise HTTPException(409, "The latest forecast was generated from older market data. Regenerate the forecast first.")

    prediction_data = {"predicted_return": prediction.predicted_return, "direction": prediction.direction}
    try:
        result = generate_signal(_bars_frame(bars), prediction_data,
                                 min_risk_reward=request.min_risk_reward)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    record = TradingSignal(
        stock_id=stock.id, symbol=stock.symbol, exchange=exchange, interval=request.interval,
        horizon=request.horizon, classification=result["classification"], score=result["score"],
        reference_price=result["reference_price"], entry_low=result["entry_low"],
        entry_high=result["entry_high"], stop_loss=result["stop_loss"],
        target_1=result["target_1"], target_2=result["target_2"],
        risk_reward=result["risk_reward"], rationale=result["rationale"],
        prediction_id=prediction.id, source_timestamp=timestamp,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {"signal_id": record.id, "symbol": stock.symbol, "exchange": exchange,
            "interval": request.interval, "horizon": request.horizon,
            "classification": result["classification"], "score": result["score"],
            "reference_price": result["reference_price"], "entry_zone":
                {"low": result["entry_low"], "high": result["entry_high"]} if result["entry_low"] is not None else None,
            "stop_loss": result["stop_loss"], "targets":
                [result["target_1"], result["target_2"]] if result["target_1"] is not None else [],
            "risk_reward": result["risk_reward"], "supporting_evidence": result["rationale"],
            "prediction_id": prediction.id, "source_timestamp": timestamp.isoformat(),
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "note": result["note"],
            "disclaimer": "Research output only; not a recommendation or instruction to trade. No orders are executed."}


@router.get("")
def list_signals(symbol: str | None = None, horizon: int | None = None,
                 limit: int = 50, db: Session = Depends(get_db)):
    query = select(TradingSignal).order_by(desc(TradingSignal.created_at)).limit(min(max(limit, 1), 200))
    if symbol:
        query = query.where(TradingSignal.symbol == symbol.upper())
    if horizon is not None:
        query = query.where(TradingSignal.horizon == horizon)
    rows = db.scalars(query).all()
    return {"signals": [{"id": row.id, "symbol": row.symbol, "exchange": row.exchange,
                          "horizon": row.horizon, "classification": row.classification,
                          "score": row.score, "reference_price": row.reference_price,
                          "entry_low": row.entry_low, "entry_high": row.entry_high,
                          "stop_loss": row.stop_loss, "target_1": row.target_1,
                          "target_2": row.target_2, "risk_reward": row.risk_reward,
                          "created_at": row.created_at.isoformat() if row.created_at else None}
                         for row in rows]}
