from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import desc, select

from app.core.config import get_settings
from app.db.session import _session_factory
from app.ml.dataset import build_return_dataset
from app.ml.prediction_service import forecast_from_artifact
from app.ml.training_service import evaluate_and_train_candidate
from app.models.market import MarketBar, Stock
from app.models.prediction import StockPrediction
from app.models.signal import TradingSignal
from app.models.training import ModelTrainingHistory
from app.providers.yahoo import YahooFinanceProvider
from app.services.market_data import sync_history
from app.signals.engine import generate_signal

logger = logging.getLogger(__name__)

# Conservative initial universe. Override with STOCKMIND_WATCHLIST, e.g. "RELIANCE:NSE,TCS:NSE".
DEFAULT_WATCHLIST = "RELIANCE:NSE,TCS:NSE,INFY:NSE,HDFCBANK:NSE,ITC:NSE"
CANDIDATE_MODELS = ("ridge", "extra_trees", "gradient_boosting")
HORIZON = 5
INTERVAL = "1d"
MIN_ROWS = 260

_state_lock = threading.Lock()
_state: dict = {
    "enabled": False,
    "running": False,
    "last_started_at": None,
    "last_completed_at": None,
    "last_result": None,
    "last_error": None,
}


def _watchlist() -> list[tuple[str, str]]:
    raw = os.getenv("STOCKMIND_WATCHLIST", DEFAULT_WATCHLIST)
    result = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":", 1)
        symbol = parts[0].strip().upper()
        exchange = parts[1].strip().upper() if len(parts) > 1 else "NSE"
        if symbol and exchange in {"NSE", "BSE", "NYSE", "NASDAQ"}:
            result.append((symbol, exchange))
    return result


def get_status() -> dict:
    with _state_lock:
        snapshot = dict(_state)
    snapshot["enabled"] = get_settings().automation_enabled
    snapshot["watchlist"] = [{"symbol": s, "exchange": e} for s, e in _watchlist()]
    snapshot["schedule"] = "Every 24 hours while the API service is running"
    snapshot["models"] = list(CANDIDATE_MODELS)
    snapshot["horizon_trading_days"] = HORIZON
    return snapshot


def run_daily_scan() -> dict:
    """Sync, validate candidate models, forecast and generate research signals."""
    with _state_lock:
        if _state["running"]:
            return {"status": "already_running"}
        _state.update(running=True, last_started_at=datetime.now(timezone.utc).isoformat(), last_error=None)

    summary = {"scanned": 0, "synced": 0, "eligible_models": 0, "predictions": 0,
               "signals": 0, "rejected_candidates": 0, "skipped": []}
    db = _session_factory()()
    provider = YahooFinanceProvider()
    settings = get_settings()
    try:
        for symbol, exchange in _watchlist():
            summary["scanned"] += 1
            try:
                sync_result = sync_history(db, provider, symbol, exchange, period="5y", interval=INTERVAL)
                summary["synced"] += int(sync_result.get("inserted", 0) + sync_result.get("updated_existing", 0) > 0)
                stock = db.scalar(select(Stock).where(Stock.symbol == symbol, Stock.exchange == exchange))
                bars = db.scalars(select(MarketBar).where(
                    MarketBar.stock_id == stock.id, MarketBar.interval == INTERVAL
                ).order_by(MarketBar.timestamp)).all()
                if len(bars) < MIN_ROWS:
                    summary["skipped"].append({"symbol": symbol, "reason": f"Only {len(bars)} daily observations; {MIN_ROWS} required"})
                    db.commit()
                    continue

                frame = pd.DataFrame([{
                    "timestamp": b.timestamp, "open": float(b.open), "high": float(b.high),
                    "low": float(b.low), "close": float(b.close), "volume": b.volume,
                } for b in bars])
                latest_timestamp = bars[-1].timestamp
                latest_signal = db.scalar(select(TradingSignal).where(
                    TradingSignal.stock_id == stock.id,
                    TradingSignal.interval == INTERVAL,
                    TradingSignal.horizon == HORIZON,
                ).order_by(desc(TradingSignal.created_at)).limit(1))
                if latest_signal is not None:
                    signal_stamp = latest_signal.source_timestamp
                    if signal_stamp.tzinfo is None:
                        signal_stamp = signal_stamp.replace(tzinfo=timezone.utc)
                    market_stamp = latest_timestamp if latest_timestamp.tzinfo else latest_timestamp.replace(tzinfo=timezone.utc)
                    if signal_stamp == market_stamp:
                        db.commit()
                        continue

                latest_training = db.scalar(select(ModelTrainingHistory).where(
                    ModelTrainingHistory.stock_id == stock.id,
                    ModelTrainingHistory.interval == INTERVAL,
                    ModelTrainingHistory.horizon == HORIZON,
                    ModelTrainingHistory.eligible.is_(True),
                    ModelTrainingHistory.artifact_version.is_not(None),
                ).order_by(desc(ModelTrainingHistory.created_at)).limit(1))

                # Re-evaluate weekly, or whenever no eligible artifact exists.
                age_days = 999
                if latest_training and latest_training.created_at:
                    created = latest_training.created_at
                    if created.tzinfo is None:
                        created = created.replace(tzinfo=timezone.utc)
                    age_days = (datetime.now(timezone.utc) - created).total_seconds() / 86400

                if latest_training is None or age_days >= 7:
                    dataset = build_return_dataset(frame, HORIZON)
                    for model_name in CANDIDATE_MODELS:
                        try:
                            outcome = evaluate_and_train_candidate(
                                model_name, dataset, HORIZON, n_splits=5,
                                min_improvement=0.0, artifact_dir=settings.artifact_dir,
                            )
                            evaluation = outcome["evaluation"]
                            artifact = outcome["artifact"]
                            row = ModelTrainingHistory(
                                stock_id=stock.id, symbol=symbol, exchange=exchange,
                                model_name=model_name, horizon=HORIZON, interval=INTERVAL,
                                dataset_rows=len(dataset.X), training_seconds=float(outcome["training_seconds"]),
                                status="eligible" if evaluation.eligible else "rejected",
                                eligible=evaluation.eligible, metrics=evaluation.metrics,
                                rejection_reasons=evaluation.rejection_reasons,
                                artifact_version=artifact["version"] if artifact else None,
                            )
                            db.add(row)
                            summary["eligible_models"] += int(evaluation.eligible)
                            summary["rejected_candidates"] += int(not evaluation.eligible)
                            db.flush()
                        except Exception as exc:  # one unavailable estimator must not block the scan
                            logger.exception("Model evaluation failed for %s/%s (%s)", symbol, exchange, model_name)
                            summary["skipped"].append({"symbol": symbol, "model": model_name, "reason": type(exc).__name__})
                    db.commit()

                # Select the eligible candidate with the lowest out-of-sample MAE.
                eligible_rows = db.scalars(select(ModelTrainingHistory).where(
                    ModelTrainingHistory.stock_id == stock.id,
                    ModelTrainingHistory.interval == INTERVAL,
                    ModelTrainingHistory.horizon == HORIZON,
                    ModelTrainingHistory.eligible.is_(True),
                    ModelTrainingHistory.artifact_version.is_not(None),
                ).order_by(desc(ModelTrainingHistory.created_at)).limit(30)).all()
                eligible_rows = [r for r in eligible_rows if r.metrics and r.metrics.get("mae") is not None]
                if not eligible_rows:
                    summary["skipped"].append({"symbol": symbol, "reason": "No model passed out-of-sample validation"})
                    db.commit()
                    continue
                best = min(eligible_rows, key=lambda r: float(r.metrics["mae"]))
                metadata_path = Path(settings.artifact_dir).resolve() / f"{best.artifact_version}.json"
                import json
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                forecast = forecast_from_artifact(
                    frame, best.artifact_version, metadata.get("feature_names", []),
                    best.metrics or {}, settings.artifact_dir,
                )
                prediction = StockPrediction(
                    stock_id=stock.id, symbol=symbol, exchange=exchange, interval=INTERVAL,
                    horizon=HORIZON, model_name=best.model_name, model_version=best.artifact_version,
                    reference_price=forecast["reference_price"], predicted_return=forecast["predicted_return"],
                    predicted_price=forecast["predicted_price"], direction=forecast["direction"],
                    lower_price_90=forecast["lower_price_90"], upper_price_90=forecast["upper_price_90"],
                    uncertainty_return_std=forecast["uncertainty_return_std"],
                    calibration_observations=forecast["calibration_observations"],
                    source_data_status=bars[-1].data_status, source_timestamp=latest_timestamp,
                    diagnostics={"interval_status": forecast["interval_status"],
                                 "training_id": best.id, "training_metrics": best.metrics,
                                 "automation": True},
                )
                db.add(prediction)
                db.flush()
                summary["predictions"] += 1

                signal_data = generate_signal(frame, {
                    "predicted_return": prediction.predicted_return,
                    "direction": prediction.direction,
                })
                signal = TradingSignal(
                    stock_id=stock.id, symbol=symbol, exchange=exchange, interval=INTERVAL,
                    horizon=HORIZON, classification=signal_data["classification"],
                    score=signal_data["score"], reference_price=signal_data["reference_price"],
                    entry_low=signal_data["entry_low"], entry_high=signal_data["entry_high"],
                    stop_loss=signal_data["stop_loss"], target_1=signal_data["target_1"],
                    target_2=signal_data["target_2"], risk_reward=signal_data["risk_reward"],
                    rationale={**signal_data["rationale"], "note": signal_data["note"], "automation": True,
                               "model": best.model_name, "model_mae": best.metrics.get("mae")},
                    prediction_id=prediction.id, source_timestamp=latest_timestamp,
                )
                db.add(signal)
                db.commit()
                summary["signals"] += 1
            except Exception as exc:
                db.rollback()
                logger.exception("Daily scan failed for %s/%s", symbol, exchange)
                summary["skipped"].append({"symbol": symbol, "reason": type(exc).__name__})

        completed = datetime.now(timezone.utc).isoformat()
        with _state_lock:
            _state.update(running=False, last_completed_at=completed, last_result=summary, last_error=None)
        return {"status": "completed", **summary, "completed_at": completed}
    except Exception as exc:
        db.rollback()
        with _state_lock:
            _state.update(running=False, last_error=type(exc).__name__)
        raise
    finally:
        db.close()


def start_scheduler() -> threading.Thread | None:
    if not get_settings().automation_enabled:
        return None

    def loop() -> None:
        import time
        # Give the API time to finish startup and pass its health check.
        time.sleep(60)
        while True:
            try:
                run_daily_scan()
            except Exception:
                logger.exception("Scheduled StockMind scan failed")
            time.sleep(24 * 60 * 60)

    thread = threading.Thread(target=loop, name="stockmind-daily-scan", daemon=True)
    thread.start()
    with _state_lock:
        _state["enabled"] = True
    return thread
