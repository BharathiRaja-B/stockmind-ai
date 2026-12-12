"""Purged expanding-window evaluation for forward-return forecasting.

A horizon-h forward-return label at row t uses the close at t+h. Therefore, a
training row whose label window overlaps a validation period must be excluded.
The `gap` between train and validation indices provides that purge.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import clone

from app.ml.evaluation import regression_metrics
from app.ml.registry import create_model


@dataclass(frozen=True)
class WalkForwardResult:
    metrics: dict[str, float | int | None]
    folds: list[dict]
    predictions: list[dict]
    eligible: bool
    rejection_reasons: list[str]


def expanding_window_splits(n_samples: int, n_splits: int = 5,
                            min_train_size: int | None = None, gap: int = 0):
    """Yield (train_indices, validation_indices) in time order with a purge gap."""
    if n_samples < 10:
        raise ValueError("At least 10 observations are required for walk-forward evaluation")
    if n_splits < 2:
        raise ValueError("n_splits must be at least 2")
    if gap < 0:
        raise ValueError("gap cannot be negative")
    min_train = min_train_size or max(5, n_samples // (n_splits + 1))
    if min_train <= 0:
        raise ValueError("min_train_size must be positive")
    # Allocate contiguous validation blocks after the initial training window.
    remaining = n_samples - min_train - gap
    if remaining < n_splits:
        raise ValueError("Not enough observations for requested folds and purge gap")
    block = remaining // n_splits
    for fold in range(n_splits):
        validation_start = min_train + gap + fold * block
        validation_end = n_samples if fold == n_splits - 1 else validation_start + block
        train_end = validation_start - gap
        train_idx = np.arange(0, train_end)
        validation_idx = np.arange(validation_start, validation_end)
        if len(train_idx) < min_train or len(validation_idx) == 0:
            raise ValueError("Invalid walk-forward fold configuration")
        yield train_idx, validation_idx


def evaluate_walk_forward(model_name: str, X: pd.DataFrame, y: pd.Series,
                           timestamps: pd.Series | None = None, horizon: int = 1,
                           n_splits: int = 5, min_train_size: int | None = None,
                           min_improvement: float = 0.0) -> WalkForwardResult:
    """Evaluate a tabular model on purged, expanding, out-of-sample folds.

    Eligibility requires lower pooled MAE than the zero-return benchmark and
    directional accuracy above 50%. This is a conservative research gate, not
    evidence of profitability or permission for automatic live deployment.
    """
    if model_name not in {"linear_regression", "ridge", "random_forest", "gradient_boosting",
                          "extra_trees", "svr", "xgboost", "lightgbm"}:
        raise ValueError("Walk-forward tabular evaluator currently supports linear_regression, ridge, random_forest, gradient_boosting, extra_trees, svr, xgboost, and lightgbm. ARIMA/LSTM/GRU require dedicated sequence-aware folds.")
    if len(X) != len(y) or len(X) < 10:
        raise ValueError("X and y must be aligned and contain at least 10 rows")
    if horizon < 1:
        raise ValueError("horizon must be positive")
    if not np.isfinite(X.to_numpy(dtype=float)).all() or not np.isfinite(y.to_numpy(dtype=float)).all():
        raise ValueError("Walk-forward evaluation requires finite features and targets")
    times = timestamps.reset_index(drop=True) if timestamps is not None else pd.Series(range(len(y)))
    if len(times) != len(y):
        raise ValueError("timestamps must align with X and y")

    actual_all: list[float] = []
    predicted_all: list[float] = []
    baseline_all: list[float] = []
    fold_rows: list[dict] = []
    prediction_rows: list[dict] = []
    for fold_no, (train_idx, valid_idx) in enumerate(
        expanding_window_splits(len(X), n_splits, min_train_size, gap=horizon), start=1
    ):
        estimator = create_model(model_name)
        estimator.fit(X.iloc[train_idx], y.iloc[train_idx])
        prediction = np.asarray(estimator.predict(X.iloc[valid_idx]), dtype=float).reshape(-1)
        actual = y.iloc[valid_idx].to_numpy(dtype=float)
        if len(prediction) != len(actual) or not np.isfinite(prediction).all():
            raise ValueError(f"Model produced invalid predictions in fold {fold_no}")
        metrics = regression_metrics(actual, prediction)
        baseline_metrics = regression_metrics(actual, np.zeros_like(actual))
        fold_rows.append({
            "fold": fold_no,
            "train_rows": int(len(train_idx)),
            "validation_rows": int(len(valid_idx)),
            "train_end": str(times.iloc[train_idx[-1]]),
            "validation_start": str(times.iloc[valid_idx[0]]),
            "validation_end": str(times.iloc[valid_idx[-1]]),
            "mae": metrics["mae"], "rmse": metrics["rmse"], "r2": metrics["r2"],
            "baseline_mae": baseline_metrics["mae"],
        })
        actual_all.extend(actual.tolist())
        predicted_all.extend(prediction.tolist())
        baseline_all.extend(np.zeros_like(actual).tolist())
        for idx, truth, pred in zip(valid_idx, actual, prediction):
            prediction_rows.append({"timestamp": str(times.iloc[idx]), "actual_return": float(truth),
                                    "predicted_return": float(pred), "fold": fold_no})

    pooled = regression_metrics(actual_all, predicted_all)
    baseline = regression_metrics(actual_all, baseline_all)
    directional = float(np.mean(np.sign(actual_all) == np.sign(predicted_all)))
    residuals = np.asarray(actual_all, dtype=float) - np.asarray(predicted_all, dtype=float)
    # Empirical residual quantiles from chronological out-of-sample folds are used
    # for an approximate prediction interval; they are not profit probabilities.
    residual_q05, residual_q95 = np.quantile(residuals, [0.05, 0.95]).tolist()
    residual_std = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else None
    improvement = float((baseline["mae"] - pooled["mae"]) / baseline["mae"]) if baseline["mae"] else 0.0
    reasons = []
    if pooled["mae"] >= baseline["mae"]:
        reasons.append("Model MAE does not beat the zero-return benchmark")
    if directional <= 0.5:
        reasons.append("Directional accuracy is not above 50%")
    if improvement < min_improvement:
        reasons.append(f"MAE improvement {improvement:.4f} is below required {min_improvement:.4f}")
    return WalkForwardResult(
        metrics={**pooled, "baseline_mae": baseline["mae"], "directional_accuracy": directional,
                 "mae_improvement_vs_zero": improvement, "oos_observations": len(actual_all),
                 "residual_q05": float(residual_q05), "residual_q95": float(residual_q95),
                 "residual_std": residual_std, "calibration_observations": len(residuals),
                 "interval_method": "empirical_90pct_chronological_oos_residual_quantiles",
                 "folds": len(fold_rows)},
        folds=fold_rows, predictions=prediction_rows, eligible=not reasons,
        rejection_reasons=reasons,
    )
