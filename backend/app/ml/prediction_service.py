"""Inference helpers for forecasts backed by eligible, versioned model artifacts."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.ml.artifacts import load_model
from app.ml.dataset import build_feature_matrix


def forecast_from_artifact(
    ohlcv: pd.DataFrame,
    artifact_version: str,
    feature_names: list[str],
    metrics: dict,
    artifact_dir: str | Path,
    neutral_band: float = 0.0025,
) -> dict:
    """Generate one forecast from the latest causal feature row.

    The interval uses empirical residual quantiles from chronological OOS folds.
    It is omitted when fewer than 30 OOS residuals are available.
    """
    if ohlcv.empty:
        raise ValueError("No OHLCV observations are available")
    if not feature_names:
        raise ValueError("Model artifact has no feature schema")

    feature_frame = build_feature_matrix(ohlcv, feature_names)
    latest = feature_frame.iloc[-1]
    row = latest[feature_names]
    if row.isna().any() or not np.isfinite(row.to_numpy(dtype=float)).all():
        raise ValueError("Latest market observation does not have all required model features")

    artifact_root = Path(artifact_dir).resolve()
    artifact_path = (artifact_root / f"{artifact_version}.joblib").resolve()
    if artifact_root not in artifact_path.parents:
        raise ValueError("Invalid model artifact path")
    model = load_model(artifact_path)
    predicted_return = float(np.asarray(model.predict(pd.DataFrame([row], columns=feature_names))).reshape(-1)[0])
    if not np.isfinite(predicted_return):
        raise ValueError("Model returned a non-finite forecast")

    reference_price = float(latest["close"])
    predicted_price = reference_price * (1.0 + predicted_return)
    if reference_price <= 0 or predicted_price <= 0:
        raise ValueError("Model forecast implies a non-positive price")

    direction = (
        "bullish" if predicted_return > neutral_band
        else "bearish" if predicted_return < -neutral_band
        else "neutral"
    )
    calibration_n = int(metrics.get("calibration_observations", 0) or 0)
    lower_price = upper_price = None
    interval_status = "insufficient_oos_calibration"
    if calibration_n >= 30 and metrics.get("residual_q05") is not None and metrics.get("residual_q95") is not None:
        lower_return = predicted_return + float(metrics["residual_q05"])
        upper_return = predicted_return + float(metrics["residual_q95"])
        lower_price = reference_price * max(0.0, 1.0 + lower_return)
        upper_price = reference_price * max(0.0, 1.0 + upper_return)
        lower_price, upper_price = min(lower_price, upper_price), max(lower_price, upper_price)
        interval_status = "empirical_90pct_chronological_oos_residuals"

    residual_std = metrics.get("residual_std")
    return {
        "reference_price": reference_price,
        "predicted_return": predicted_return,
        "predicted_price": predicted_price,
        "direction": direction,
        "lower_price_90": lower_price,
        "upper_price_90": upper_price,
        "uncertainty_return_std": float(residual_std) if residual_std is not None else None,
        "calibration_observations": calibration_n,
        "interval_status": interval_status,
        "source_timestamp": pd.Timestamp(latest["timestamp"]).isoformat(),
        "feature_timestamp": pd.Timestamp(latest["timestamp"]).isoformat(),
    }
