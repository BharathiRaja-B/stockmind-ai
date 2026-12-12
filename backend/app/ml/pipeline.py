"""Fit and persist one estimator for a single forecast horizon.

This is a low-level fit primitive. Phase 5 adds walk-forward orchestration,
production promotion gates, training history, and scheduled retraining.
"""
from __future__ import annotations

from time import perf_counter

from app.ml.artifacts import save_model
from app.ml.evaluation import chronological_split, regression_metrics
from app.ml.registry import create_model


def fit_model(name: str, X, y, horizon: int, feature_names: list[str] | tuple[str, ...],
              artifact_dir: str = "artifacts", test_fraction: float = 0.2) -> dict:
    X_train, X_test, y_train, y_test = chronological_split(X, y, test_fraction)
    model = create_model(name)
    started = perf_counter()
    if name == "arima":
        # ARIMA is a univariate benchmark on the training target-return sequence.
        model.fit(y_train)
        predictions = model.predict(steps=len(y_test))
    elif name in {"lstm", "gru"}:
        model.fit(X_train, y_train)
        # Supply the final training context so the first validation forecast has a full window.
        context = X_train.tail(model.sequence_length)
        predictions = model.predict(__import__("pandas").concat([context, X_test]))
    else:
        model.fit(X_train, y_train)
        predictions = model.predict(X_test)
    elapsed = perf_counter() - started
    metrics = regression_metrics(y_test, predictions)
    metadata = save_model(model, name, horizon, feature_names, metrics, artifact_dir)
    return {**metadata, "training_rows": len(X_train), "validation_rows": len(X_test),
            "training_seconds": elapsed}
