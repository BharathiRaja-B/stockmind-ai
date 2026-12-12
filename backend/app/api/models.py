from pathlib import Path
from time import perf_counter

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.core.config import get_settings
from app.ml.dataset import build_return_dataset
from app.ml.prediction_service import forecast_from_artifact
from app.ml.pipeline import fit_model
from app.ml.registry import available_models
from app.models.market import MarketBar, Stock
from app.models.prediction import StockPrediction

router = APIRouter(prefix="/models", tags=["machine-learning"])


class TrainRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    interval: str = "1d"
    horizon: int = Field(default=5, ge=1, le=252)
    model_name: str
    test_fraction: float = Field(default=0.2, gt=0.05, lt=0.5)


@router.get("")
def list_models():
    return {"models": available_models(), "target": "forward_close_to_close_return",
            "note": "Availability does not imply a model has been trained or validated."}


@router.post("/train")
def train_one_model(request: TrainRequest, db: Session = Depends(get_db)):
    exchange = request.exchange.upper()
    stock = db.scalar(select(Stock).where(Stock.symbol == request.symbol.upper(), Stock.exchange == exchange))
    if stock is None:
        raise HTTPException(404, "Stock not found. Synchronize historical data first.")
    bars = db.scalars(select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == request.interval
    ).order_by(MarketBar.timestamp)).all()
    if len(bars) < 260:
        raise HTTPException(422, "At least 260 OHLCV observations are required for this training endpoint.")
    frame = pd.DataFrame([{"timestamp": b.timestamp, "open": float(b.open), "high": float(b.high),
                           "low": float(b.low), "close": float(b.close), "volume": b.volume} for b in bars])
    try:
        dataset = build_return_dataset(frame, request.horizon)
        result = fit_model(request.model_name, dataset.X, dataset.y, request.horizon,
                           dataset.feature_names, artifact_dir=get_settings().artifact_dir,
                           test_fraction=request.test_fraction)
    except (ValueError, KeyError, RuntimeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"symbol": stock.symbol, "exchange": exchange, "interval": request.interval,
            "horizon": request.horizon, "target": "forward_close_to_close_return",
            "validation_method": "single chronological holdout; walk-forward evaluation is Phase 5",
            "result": result,
            "warning": "Experimental research model. A single holdout is not sufficient for production promotion."}

# Phase 5: purged walk-forward evaluation and candidate promotion history.
from app.models.training import ModelTrainingHistory
from app.ml.training_service import evaluate_and_train_candidate


class EvaluateRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    interval: str = "1d"
    horizon: int = Field(default=5, ge=1, le=252)
    model_name: str
    n_splits: int = Field(default=5, ge=2, le=10)
    min_improvement: float = Field(default=0.0, ge=0.0, le=0.9)


@router.post("/evaluate")
def evaluate_candidate(request: EvaluateRequest, db: Session = Depends(get_db)):
    """Run purged walk-forward evaluation and save eligible candidate artifacts."""
    exchange = request.exchange.upper()
    stock = db.scalar(select(Stock).where(
        Stock.symbol == request.symbol.upper(), Stock.exchange == exchange
    ))
    if stock is None:
        raise HTTPException(404, "Stock not found. Synchronize historical data first.")
    bars = db.scalars(select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == request.interval
    ).order_by(MarketBar.timestamp)).all()
    if len(bars) < max(260, request.horizon * (request.n_splits + 2)):
        raise HTTPException(422, "Insufficient OHLCV history for requested horizon and folds.")
    frame = pd.DataFrame([{"timestamp": b.timestamp, "open": float(b.open),
                           "high": float(b.high), "low": float(b.low),
                           "close": float(b.close), "volume": b.volume} for b in bars])
    started = perf_counter()
    try:
        dataset = build_return_dataset(frame, request.horizon)
        outcome = evaluate_and_train_candidate(
            request.model_name, dataset, request.horizon, request.n_splits,
            request.min_improvement, artifact_dir=get_settings().artifact_dir,
        )
    except (ValueError, KeyError, RuntimeError, ImportError) as exc:
        raise HTTPException(422, str(exc)) from exc
    evaluation = outcome["evaluation"]
    artifact = outcome["artifact"]
    history = ModelTrainingHistory(
        stock_id=stock.id, symbol=stock.symbol, exchange=exchange,
        model_name=request.model_name, horizon=request.horizon,
        interval=request.interval, dataset_rows=len(dataset.X),
        training_seconds=float(outcome["training_seconds"]),
        status="eligible" if evaluation.eligible else "rejected",
        eligible=evaluation.eligible, metrics=evaluation.metrics,
        rejection_reasons=evaluation.rejection_reasons,
        artifact_version=artifact["version"] if artifact else None,
    )
    db.add(history)
    db.commit()
    db.refresh(history)
    return {
        "training_id": history.id, "symbol": stock.symbol, "exchange": exchange,
        "model_name": request.model_name, "horizon": request.horizon,
        "validation_method": "purged expanding-window walk-forward",
        "eligible_for_candidate_promotion": evaluation.eligible,
        "rejection_reasons": evaluation.rejection_reasons,
        "metrics": evaluation.metrics, "folds": evaluation.folds,
        "artifact": artifact, "training_seconds": outcome["training_seconds"],
        "warning": "Eligibility is a research gate, not evidence of profitability or an instruction to trade.",
    }


@router.get("/history")
def training_history(symbol: str | None = None, horizon: int | None = None,
                     limit: int = 50, db: Session = Depends(get_db)):
    """Return recent model evaluation and promotion records."""
    query = select(ModelTrainingHistory).order_by(desc(ModelTrainingHistory.created_at))
    if symbol:
        query = query.where(ModelTrainingHistory.symbol == symbol.upper())
    if horizon is not None:
        query = query.where(ModelTrainingHistory.horizon == horizon)
    rows = db.scalars(query.limit(min(max(limit, 1), 200))).all()
    return {"items": [{
        "id": row.id, "symbol": row.symbol, "exchange": row.exchange,
        "model_name": row.model_name, "horizon": row.horizon,
        "dataset_rows": row.dataset_rows, "status": row.status,
        "eligible": row.eligible, "metrics": row.metrics,
        "rejection_reasons": row.rejection_reasons,
        "artifact_version": row.artifact_version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


class PredictRequest(BaseModel):
    symbol: str = Field(min_length=1, max_length=32)
    exchange: str = "NSE"
    interval: str = "1d"
    horizon: int = Field(default=5, ge=1, le=252)
    model_name: str | None = None
    neutral_band: float = Field(default=0.0025, ge=0.0, le=0.05)


@router.post("/predict")
def create_prediction(request: PredictRequest, db: Session = Depends(get_db)):
    """Forecast using the newest eligible model evaluated for this exact stock/horizon."""
    exchange = request.exchange.upper()
    stock = db.scalar(select(Stock).where(
        Stock.symbol == request.symbol.upper(), Stock.exchange == exchange
    ))
    if stock is None:
        raise HTTPException(404, "Stock not found. Synchronize historical data first.")

    history_query = select(ModelTrainingHistory).where(
        ModelTrainingHistory.stock_id == stock.id,
        ModelTrainingHistory.interval == request.interval,
        ModelTrainingHistory.horizon == request.horizon,
        ModelTrainingHistory.eligible.is_(True),
        ModelTrainingHistory.artifact_version.is_not(None),
    )
    if request.model_name:
        history_query = history_query.where(ModelTrainingHistory.model_name == request.model_name)
    training = db.scalar(history_query.order_by(desc(ModelTrainingHistory.created_at)).limit(1))
    if training is None:
        raise HTTPException(
            409,
            "No eligible model artifact exists for this stock, interval and horizon. "
            "Run POST /api/models/evaluate first and satisfy its out-of-sample eligibility gate.",
        )

    bars = db.scalars(select(MarketBar).where(
        MarketBar.stock_id == stock.id, MarketBar.interval == request.interval
    ).order_by(MarketBar.timestamp)).all()
    if len(bars) < 220:
        raise HTTPException(422, "Insufficient stored history to calculate the model's latest features.")
    frame = pd.DataFrame([{
        "timestamp": bar.timestamp, "open": float(bar.open), "high": float(bar.high),
        "low": float(bar.low), "close": float(bar.close), "volume": bar.volume,
    } for bar in bars])

    artifact_root = Path(get_settings().artifact_dir).resolve()
    try:
        artifact_metadata_path = artifact_root / f"{training.artifact_version}.json"
        if not artifact_metadata_path.is_file():
            raise FileNotFoundError("Artifact metadata is missing")
        import json
        metadata = json.loads(artifact_metadata_path.read_text(encoding="utf-8"))
        if metadata.get("version") != training.artifact_version:
            raise ValueError("Artifact metadata version does not match training history")
        forecast = forecast_from_artifact(
            frame, training.artifact_version, metadata.get("feature_names", []),
            training.metrics or {}, artifact_root, request.neutral_band,
        )
    except (FileNotFoundError, ValueError, KeyError, RuntimeError) as exc:
        raise HTTPException(422, f"Forecast unavailable: {exc}") from exc

    source_bar = bars[-1]
    prediction = StockPrediction(
        stock_id=stock.id, symbol=stock.symbol, exchange=exchange, interval=request.interval,
        horizon=request.horizon, model_name=training.model_name,
        model_version=training.artifact_version,
        reference_price=forecast["reference_price"], predicted_return=forecast["predicted_return"],
        predicted_price=forecast["predicted_price"], direction=forecast["direction"],
        lower_price_90=forecast["lower_price_90"], upper_price_90=forecast["upper_price_90"],
        uncertainty_return_std=forecast["uncertainty_return_std"],
        calibration_observations=forecast["calibration_observations"],
        source_data_status=source_bar.data_status, source_timestamp=source_bar.timestamp,
        diagnostics={"interval_status": forecast["interval_status"],
                     "training_id": training.id, "training_metrics": training.metrics},
    )
    db.add(prediction)
    db.commit()
    db.refresh(prediction)
    return {
        "prediction_id": prediction.id, "symbol": stock.symbol, "exchange": exchange,
        "interval": request.interval, "horizon_trading_observations": request.horizon,
        "model": {"name": training.model_name, "version": training.artifact_version,
                  "training_id": training.id},
        **forecast,
        "expected_move_pct": forecast["predicted_return"] * 100,
        "source": {"provider": source_bar.provider, "data_status": source_bar.data_status,
                   "last_observation": source_bar.timestamp.isoformat()},
        "created_at": prediction.created_at.isoformat() if prediction.created_at else None,
        "warning": "Research forecast, not a trading instruction. Model uncertainty is not the probability of profit.",
    }


@router.get("/predictions")
def list_predictions(symbol: str | None = None, horizon: int | None = None,
                     limit: int = 50, db: Session = Depends(get_db)):
    query = select(StockPrediction).order_by(desc(StockPrediction.created_at))
    if symbol:
        query = query.where(StockPrediction.symbol == symbol.upper())
    if horizon is not None:
        query = query.where(StockPrediction.horizon == horizon)
    rows = db.scalars(query.limit(min(max(limit, 1), 200))).all()
    return {"items": [{
        "id": row.id, "symbol": row.symbol, "exchange": row.exchange,
        "horizon": row.horizon, "model_name": row.model_name,
        "model_version": row.model_version, "reference_price": row.reference_price,
        "predicted_return": row.predicted_return, "predicted_price": row.predicted_price,
        "direction": row.direction, "lower_price_90": row.lower_price_90,
        "upper_price_90": row.upper_price_90, "source_data_status": row.source_data_status,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}
