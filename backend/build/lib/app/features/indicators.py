"""Causal technical indicators calculated only from current and past OHLCV rows.

Warm-up periods are intentionally returned as NaN; callers should not interpret them
as zero or as a neutral signal. Input timestamps must be ordered chronologically.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = {"timestamp", "open", "high", "low", "close", "volume"}


def _validate_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {', '.join(sorted(missing))}")
    data = frame.copy()
    data["timestamp"] = pd.to_datetime(data["timestamp"], utc=True, errors="coerce")
    if data["timestamp"].isna().any():
        raise ValueError("OHLCV timestamps must be valid")
    for column in ("open", "high", "low", "close", "volume"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    if data[list(REQUIRED_COLUMNS - {"timestamp"})].isna().any().any():
        raise ValueError("OHLCV numeric values cannot be null or non-numeric")
    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive")
    if (data["volume"] < 0).any():
        raise ValueError("Volume cannot be negative")
    if (data["high"] < data[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError("High must be at least open, close and low")
    if (data["low"] > data[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError("Low must be at most open, close and high")
    data = data.sort_values("timestamp", kind="stable").drop_duplicates("timestamp", keep="last")
    return data.reset_index(drop=True)


def calculate_indicators(frame: pd.DataFrame, annualization_periods: int = 252) -> pd.DataFrame:
    """Calculate the StockMind indicator set; output retains all input OHLCV columns."""
    if annualization_periods <= 0:
        raise ValueError("annualization_periods must be positive")
    data = _validate_ohlcv(frame)
    if data.empty:
        return data

    close, high, low, volume = data.close, data.high, data.low, data.volume

    # Trend
    data["sma_20"] = close.rolling(20, min_periods=20).mean()
    data["sma_50"] = close.rolling(50, min_periods=50).mean()
    data["sma_200"] = close.rolling(200, min_periods=200).mean()
    data["ema_12"] = close.ewm(span=12, adjust=False, min_periods=12).mean()
    data["ema_26"] = close.ewm(span=26, adjust=False, min_periods=26).mean()
    data["macd"] = data.ema_12 - data.ema_26
    data["macd_signal"] = data.macd.ewm(span=9, adjust=False, min_periods=9).mean()
    data["macd_histogram"] = data.macd - data.macd_signal

    # Directional movement / ADX (Wilder-style exponential smoothing)
    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=data.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=data.index)
    previous_close = close.shift(1)
    true_range = pd.concat(
        [high - low, (high - previous_close).abs(), (low - previous_close).abs()], axis=1
    ).max(axis=1)
    atr14 = true_range.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr14
    minus_di = 100 * minus_dm.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean() / atr14
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    data["plus_di_14"] = plus_di
    data["minus_di_14"] = minus_di
    data["adx_14"] = dx.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()

    # Momentum
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_loss == 0) & (avg_gain == 0), 50)
    data["rsi_14"] = rsi
    lowest_low = low.rolling(14, min_periods=14).min()
    highest_high = high.rolling(14, min_periods=14).max()
    stoch_k = 100 * (close - lowest_low) / (highest_high - lowest_low).replace(0, np.nan)
    data["stoch_k_14"] = stoch_k
    data["stoch_d_3"] = stoch_k.rolling(3, min_periods=3).mean()
    data["roc_12"] = close.pct_change(12, fill_method=None) * 100

    # Volatility
    data["atr_14"] = atr14
    data["bb_middle_20"] = close.rolling(20, min_periods=20).mean()
    rolling_std = close.rolling(20, min_periods=20).std(ddof=0)
    data["bb_upper_20"] = data.bb_middle_20 + 2 * rolling_std
    data["bb_lower_20"] = data.bb_middle_20 - 2 * rolling_std
    log_returns = np.log(close / close.shift(1))
    data["historical_volatility_20"] = (
        log_returns.rolling(20, min_periods=20).std(ddof=1) * np.sqrt(annualization_periods) * 100
    )

    # Volume. VWAP resets at each UTC calendar session for intraday data.
    typical_price = (high + low + close) / 3
    session = data.timestamp.dt.floor("D")
    cumulative_pv = (typical_price * volume).groupby(session).cumsum()
    cumulative_volume = volume.groupby(session).cumsum().replace(0, np.nan)
    data["vwap"] = cumulative_pv / cumulative_volume
    data["obv"] = (np.sign(close.diff()).fillna(0) * volume).cumsum()
    data["volume_sma_20"] = volume.rolling(20, min_periods=20).mean()

    return data.replace([np.inf, -np.inf], np.nan)
