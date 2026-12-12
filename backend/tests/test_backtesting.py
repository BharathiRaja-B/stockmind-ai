import numpy as np
import pandas as pd
import pytest

from app.backtesting.engine import BacktestConfig, run_backtest


def sample_frame(n=140):
    dates = pd.date_range("2024-01-01", periods=n, freq="B", tz="UTC")
    close = np.linspace(100, 160, n) + np.sin(np.arange(n) / 4) * 2
    return pd.DataFrame({"timestamp": dates, "open": close - 0.2, "high": close + 1,
                         "low": close - 1, "close": close, "volume": 1000})


def test_backtest_returns_metrics_and_curve():
    result = run_backtest(sample_frame(), BacktestConfig(fast_window=5, slow_window=15))
    assert result["bars_used"] == 140
    assert len(result["equity_curve"]) == 140
    assert result["metrics"]["final_equity"] > 0
    assert result["metrics"]["max_drawdown_pct"] <= 0


def test_buy_and_hold_executes_after_signal_bar():
    result = run_backtest(sample_frame(), BacktestConfig(strategy="buy_and_hold"))
    assert result["trades"]
    assert result["trades"][0]["entry_time"] == sample_frame().iloc[1].timestamp.isoformat()


def test_invalid_windows_rejected():
    with pytest.raises(ValueError, match="fast_window"):
        run_backtest(sample_frame(), BacktestConfig(fast_window=20, slow_window=10))


def test_negative_cost_rejected():
    with pytest.raises(ValueError, match="Costs"):
        run_backtest(sample_frame(), BacktestConfig(transaction_cost_bps=-1))


def test_missing_ohlcv_rejected():
    frame = sample_frame().drop(columns=["volume"])
    with pytest.raises(ValueError, match="Missing OHLCV"):
        run_backtest(frame, BacktestConfig())
