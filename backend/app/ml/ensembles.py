"""Simple ensemble helpers; weights must be selected on validation data only."""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import StackingRegressor
from sklearn.linear_model import Ridge


def weighted_average(predictions: dict[str, np.ndarray], weights: dict[str, float]) -> np.ndarray:
    if not predictions or set(predictions) != set(weights):
        raise ValueError("Predictions and weights must contain the same non-empty model keys")
    if any(weight < 0 for weight in weights.values()) or sum(weights.values()) <= 0:
        raise ValueError("Weights must be non-negative and sum to a positive value")
    arrays = [np.asarray(predictions[key], dtype=float) for key in predictions]
    if any(arr.shape != arrays[0].shape for arr in arrays):
        raise ValueError("All prediction arrays must have the same shape")
    if any(not np.isfinite(arr).all() for arr in arrays):
        raise ValueError("Predictions must be finite")
    total = sum(weights.values())
    return sum(np.asarray(predictions[key]) * weights[key] for key in predictions) / total


def build_stacking_model(estimators):
    """Build a stacking regressor with a regularized meta-learner."""
    if len(estimators) < 2:
        raise ValueError("Stacking requires at least two base estimators")
    return StackingRegressor(estimators=estimators, final_estimator=Ridge(alpha=1.0),
                             cv=5, passthrough=False, n_jobs=-1)
