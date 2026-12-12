"""Central registry for tabular regression estimators."""
from __future__ import annotations

from typing import Callable

from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor, ExtraTreesRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR

MODEL_REGISTRY: dict[str, Callable[[], object]] = {
    "linear_regression": LinearRegression,
    "ridge": Ridge,
    "random_forest": lambda: RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=42, n_jobs=-1),
    "gradient_boosting": lambda: GradientBoostingRegressor(n_estimators=200, learning_rate=0.03, max_depth=2, loss="huber", random_state=42),
    "extra_trees": lambda: ExtraTreesRegressor(n_estimators=300, min_samples_leaf=3, random_state=42, n_jobs=-1),
    "svr": lambda: make_pipeline(StandardScaler(), SVR(C=1.0, epsilon=0.01, kernel="rbf")),
}


def create_model(name: str):
    """Instantiate a registered model; optional libraries are imported lazily."""
    if name in MODEL_REGISTRY:
        return MODEL_REGISTRY[name]()
    if name == "lstm":
        from app.ml.neural import LSTMRegressor
        return LSTMRegressor()
    if name == "gru":
        from app.ml.neural import GRURegressor
        return GRURegressor()
    if name == "arima":
        from app.ml.timeseries import ARIMAForecaster
        return ARIMAForecaster()
    if name == "xgboost":
        try:
            from xgboost import XGBRegressor
        except ImportError as exc:
            raise RuntimeError("Install the 'xgboost' extra to use XGBoost") from exc
        return XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.03,
                            subsample=0.85, colsample_bytree=0.85, objective="reg:squarederror",
                            random_state=42, n_jobs=-1)
    if name == "lightgbm":
        try:
            from lightgbm import LGBMRegressor
        except ImportError as exc:
            raise RuntimeError("Install the 'lightgbm' extra to use LightGBM") from exc
        return LGBMRegressor(n_estimators=300, max_depth=-1, num_leaves=15,
                             learning_rate=0.03, verbosity=-1, random_state=42, n_jobs=-1)
    raise KeyError(f"Unknown model '{name}'. Available: {', '.join(available_models())}")


def available_models() -> list[str]:
    return [*MODEL_REGISTRY, "xgboost", "lightgbm", "arima", "lstm", "gru"]
