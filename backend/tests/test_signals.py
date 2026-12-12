import numpy as np
import pandas as pd
import pytest

from app.signals.engine import generate_signal


def sample_ohlcv(n: int = 300) -> pd.DataFrame:
    t = np.arange(n, dtype=float)
    close = 100 + 0.08 * t + 2.0 * np.sin(t / 5.0)
    return pd.DataFrame({
        "timestamp": pd.date_range("2024-01-01", periods=n, freq="B", tz="UTC"),
        "open": close - 0.2,
        "high": close + 0.8,
        "low": close - 0.8,
        "close": close,
        "volume": (100_000 + 20_000 * (1 + np.sin(t / 3))).astype(int),
    })


def test_missing_prediction_never_creates_trade_signal():
    result = generate_signal(sample_ohlcv(), None)
    assert result["classification"] == "AVOID"
    assert result["entry_low"] is None
    assert result["stop_loss"] is None


def test_prediction_and_indicators_produce_bounded_levels():
    result = generate_signal(sample_ohlcv(), {"predicted_return": 0.04, "direction": "bullish"})
    assert result["classification"] in {"BUY", "HOLD", "AVOID"}
    if result["classification"] == "BUY":
        assert result["stop_loss"] < result["entry_low"] <= result["entry_high"]
        assert result["target_1"] > result["entry_high"]
        assert result["risk_reward"] >= 1.5


def test_insufficient_history_is_rejected():
    with pytest.raises(ValueError, match="220"):
        generate_signal(sample_ohlcv(100), {"predicted_return": 0.03, "direction": "bullish"})


def test_invalid_prediction_returns_avoid():
    result = generate_signal(sample_ohlcv(), {"predicted_return": float("nan"), "direction": "bullish"})
    assert result["classification"] == "AVOID"
