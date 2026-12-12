"""ARIMA forecasting adapter. Intended as a univariate close-price benchmark."""
from __future__ import annotations


class ARIMAForecaster:
    def __init__(self, order: tuple[int, int, int] = (2, 1, 2)):
        self.order = order
        self.result = None

    def fit(self, values):
        try:
            from statsmodels.tsa.arima.model import ARIMA
        except ImportError as exc:
            raise RuntimeError("Install statsmodels to use ARIMA") from exc
        series = values.astype(float)
        if len(series) < max(30, sum(self.order) * 5):
            raise ValueError("ARIMA requires a longer historical series")
        self.result = ARIMA(series, order=self.order).fit()
        return self

    def predict(self, steps: int = 1):
        if self.result is None:
            raise RuntimeError("ARIMA model must be fitted before prediction")
        if steps < 1:
            raise ValueError("steps must be positive")
        return self.result.forecast(steps=steps).to_numpy()
