"""Regression metrics and strictly chronological split helpers."""
from __future__ import annotations

import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


def regression_metrics(y_true, y_pred) -> dict[str, float | None]:
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    if actual.size == 0 or actual.size != predicted.size:
        raise ValueError("y_true and y_pred must be non-empty arrays of equal length")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError("Metrics require finite actual and predicted values")
    nonzero = np.abs(actual) > 1e-12
    mape = float(np.mean(np.abs((actual[nonzero] - predicted[nonzero]) / actual[nonzero])) * 100) if nonzero.any() else None
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "mape_pct": mape,
        "r2": float(r2_score(actual, predicted)) if actual.size >= 2 else None,
    }


def chronological_split(X, y, test_fraction: float = 0.2):
    """Split in original order; never shuffle time-series observations."""
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1")
    if len(X) != len(y) or len(X) < 3:
        raise ValueError("At least three aligned observations are required")
    split_at = int(len(X) * (1.0 - test_fraction))
    split_at = min(max(split_at, 1), len(X) - 1)
    return X.iloc[:split_at], X.iloc[split_at:], y.iloc[:split_at], y.iloc[split_at:]
