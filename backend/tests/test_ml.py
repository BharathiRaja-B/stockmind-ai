import numpy as np
import pandas as pd
import pytest

from app.ml.dataset import build_return_dataset
from app.ml.evaluation import chronological_split, regression_metrics
from app.ml.ensembles import weighted_average
from app.ml.registry import available_models, create_model


def sample_ohlcv(rows=500):
    rng = np.random.default_rng(7)
    returns = rng.normal(0.0004, 0.012, rows)
    close = 100 * np.cumprod(1 + returns)
    return pd.DataFrame({
        "timestamp": pd.date_range("2020-01-01", periods=rows, freq="B", tz="UTC"),
        "open": close * (1 - 0.002), "high": close * 1.01,
        "low": close * 0.99, "close": close,
        "volume": rng.integers(1000, 10000, rows),
    })


def test_dataset_uses_forward_return_and_causal_features():
    frame = sample_ohlcv()
    dataset = build_return_dataset(frame, horizon=5)
    first_timestamp = dataset.timestamps.iloc[0]
    row = frame.loc[frame.timestamp == first_timestamp].index[0]
    expected = frame.close.iloc[row + 5] / frame.close.iloc[row] - 1
    assert dataset.y.iloc[0] == pytest.approx(expected)
    assert dataset.timestamps.max() < frame.timestamp.iloc[-1]
    assert "target_return" not in dataset.X.columns


def test_dataset_rejects_insufficient_history():
    with pytest.raises(ValueError, match="Insufficient"):
        build_return_dataset(sample_ohlcv(40), horizon=5)


def test_chronological_split_does_not_shuffle():
    X = pd.DataFrame({"x": range(10)})
    y = pd.Series(range(10))
    X_train, X_test, y_train, y_test = chronological_split(X, y, 0.2)
    assert X_train.x.tolist() == list(range(8))
    assert X_test.x.tolist() == [8, 9]
    assert y_train.tolist() == list(range(8))
    assert y_test.tolist() == [8, 9]


def test_regression_metrics():
    metrics = regression_metrics([1, 2, 3], [1, 2, 4])
    assert metrics["mae"] == pytest.approx(1 / 3)
    assert metrics["rmse"] == pytest.approx((1 / 3) ** 0.5)


def test_weighted_ensemble():
    result = weighted_average({"a": np.array([1., 2.]), "b": np.array([3., 4.])},
                              {"a": 1, "b": 3})
    np.testing.assert_allclose(result, [2.5, 3.5])


def test_registry_exposes_requested_families():
    names = available_models()
    for name in ["linear_regression", "random_forest", "gradient_boosting", "svr",
                 "xgboost", "lightgbm", "arima", "lstm", "gru"]:
        assert name in names
    assert create_model("random_forest") is not None


def test_expanding_window_splits_are_ordered_and_purged():
    from app.ml.walk_forward import expanding_window_splits

    folds = list(expanding_window_splits(100, n_splits=4, min_train_size=40, gap=5))
    assert len(folds) == 4
    previous_validation_end = -1
    for train_idx, validation_idx in folds:
        assert train_idx[-1] < validation_idx[0]
        assert validation_idx[0] - train_idx[-1] - 1 == 5
        assert validation_idx[0] > previous_validation_end
        previous_validation_end = validation_idx[-1]


def test_walk_forward_evaluation_reports_zero_baseline_and_gate():
    from app.ml.walk_forward import evaluate_walk_forward

    # Strong linear relationship makes this deterministic test model beat zero.
    x = np.linspace(-1, 1, 160)
    X = pd.DataFrame({"signal": x, "signal_sq": x ** 2})
    y = pd.Series(0.02 * x + 0.0001 * np.sin(np.arange(len(x))))
    timestamps = pd.Series(pd.date_range("2023-01-01", periods=len(x), freq="B", tz="UTC"))
    result = evaluate_walk_forward("linear_regression", X, y, timestamps,
                                   horizon=3, n_splits=4, min_train_size=50)
    assert result.metrics["folds"] == 4
    assert result.metrics["oos_observations"] > 0
    assert result.metrics["baseline_mae"] >= 0
    assert len(result.predictions) == result.metrics["oos_observations"]


def test_walk_forward_rejects_non_tabular_forecasters():
    from app.ml.walk_forward import evaluate_walk_forward

    X = pd.DataFrame({"x": range(30)})
    y = pd.Series(np.linspace(0, 1, 30))
    with pytest.raises(ValueError, match="dedicated sequence-aware"):
        evaluate_walk_forward("arima", X, y, horizon=2)


def test_feature_matrix_includes_latest_unlabeled_market_row():
    from app.ml.dataset import build_feature_matrix

    frame = sample_ohlcv(300)
    features = build_feature_matrix(frame)
    assert features.timestamp.iloc[-1] == frame.timestamp.iloc[-1]
    assert features.close.iloc[-1] == pytest.approx(frame.close.iloc[-1])
    assert "target_return" not in features.columns


def test_forecast_uses_oos_residual_quantiles_and_labels_direction(tmp_path):
    import joblib
    from sklearn.dummy import DummyRegressor
    from app.ml.dataset import DEFAULT_FEATURES, build_feature_matrix
    from app.ml.prediction_service import forecast_from_artifact

    frame = sample_ohlcv(320)
    matrix = build_feature_matrix(frame, DEFAULT_FEATURES)
    train = matrix[DEFAULT_FEATURES].dropna()
    model = DummyRegressor(strategy="constant", constant=0.03)
    model.fit(train, np.zeros(len(train)))
    joblib.dump(model, tmp_path / "dummy_h5_v1.joblib")

    result = forecast_from_artifact(
        frame, "dummy_h5_v1", DEFAULT_FEATURES,
        {"calibration_observations": 80, "residual_q05": -0.01,
         "residual_q95": 0.02, "residual_std": 0.01}, tmp_path,
    )
    assert result["predicted_return"] == pytest.approx(0.03)
    assert result["direction"] == "bullish"
    assert result["lower_price_90"] is not None
    assert result["upper_price_90"] > result["lower_price_90"]
    assert result["interval_status"] == "empirical_90pct_chronological_oos_residuals"


def test_forecast_does_not_invent_interval_without_enough_calibration(tmp_path):
    import joblib
    from sklearn.dummy import DummyRegressor
    from app.ml.dataset import DEFAULT_FEATURES, build_feature_matrix
    from app.ml.prediction_service import forecast_from_artifact

    frame = sample_ohlcv(320)
    matrix = build_feature_matrix(frame, DEFAULT_FEATURES)
    train = matrix[DEFAULT_FEATURES].dropna()
    model = DummyRegressor(strategy="constant", constant=0.0).fit(train, np.zeros(len(train)))
    joblib.dump(model, tmp_path / "dummy_h1_v1.joblib")
    result = forecast_from_artifact(
        frame, "dummy_h1_v1", DEFAULT_FEATURES,
        {"calibration_observations": 12, "residual_q05": -0.01, "residual_q95": 0.01}, tmp_path,
    )
    assert result["direction"] == "neutral"
    assert result["lower_price_90"] is None
    assert result["upper_price_90"] is None
    assert result["interval_status"] == "insufficient_oos_calibration"
