from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from app.features.indicators import calculate_indicators


def sample_data(n=260):
    dates = [datetime(2024, 1, 1, tzinfo=timezone.utc) + timedelta(days=i) for i in range(n)]
    close = np.linspace(100, 160, n) + np.sin(np.arange(n) / 5)
    return pd.DataFrame({
        "timestamp": dates,
        "open": close - 0.5,
        "high": close + 1.0,
        "low": close - 1.0,
        "close": close,
        "volume": np.full(n, 10000),
    })


def test_indicator_columns_and_warmup():
    result = calculate_indicators(sample_data())
    expected = {
        "sma_20", "sma_50", "sma_200", "ema_12", "ema_26", "macd",
        "macd_signal", "macd_histogram", "adx_14", "rsi_14", "stoch_k_14",
        "stoch_d_3", "roc_12", "bb_upper_20", "bb_lower_20", "atr_14",
        "historical_volatility_20", "obv", "vwap", "volume_sma_20",
    }
    assert expected.issubset(result.columns)
    assert pd.isna(result.loc[0, "sma_20"])
    assert pd.notna(result.loc[19, "sma_20"])
    assert pd.notna(result.loc[259, "sma_200"])
    assert result.loc[259, "rsi_14"] > 50


def test_indicators_are_causal():
    original = sample_data(100)
    baseline = calculate_indicators(original)
    changed_future = original.copy()
    changed_future.loc[80:, ["open", "high", "low", "close"]] *= 3
    recalculated = calculate_indicators(changed_future)
    pd.testing.assert_series_equal(
        baseline.loc[:79, "rsi_14"], recalculated.loc[:79, "rsi_14"]
    )
    pd.testing.assert_series_equal(
        baseline.loc[:79, "sma_20"], recalculated.loc[:79, "sma_20"]
    )


def test_invalid_ohlcv_is_rejected():
    data = sample_data(30)
    data.loc[0, "high"] = 1
    with pytest.raises(ValueError, match="High must"):
        calculate_indicators(data)


def test_empty_input_returns_empty_frame_with_schema():
    data = sample_data(0)
    result = calculate_indicators(data)
    assert result.empty
