"""Leakage-aware supervised dataset construction for stock return forecasting."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.features.indicators import calculate_indicators

DEFAULT_FEATURES = [
    "return_1d", "return_5d", "return_20d", "sma_gap_20", "sma_gap_50",
    "ema_gap_12", "ema_gap_26", "macd_pct", "rsi_14", "stoch_k_14",
    "roc_12", "adx_14", "atr_pct", "bb_width_pct", "historical_volatility_20",
    "volume_ratio_20", "obv_change_5d",
]

@dataclass(frozen=True)
class ReturnDataset:
    X: pd.DataFrame
    y: pd.Series
    timestamps: pd.Series
    horizon: int
    feature_names: tuple[str, ...]


def build_feature_matrix(
    ohlcv: pd.DataFrame,
    feature_columns: list[str] | None = None,
    annualization_periods: int = 252,
) -> pd.DataFrame:
    """Build causal features for every OHLCV row, including the latest unlabeled row."""
    frame = calculate_indicators(ohlcv, annualization_periods=annualization_periods)
    close = frame["close"].astype(float)
    frame["return_1d"] = close.pct_change(1, fill_method=None)
    frame["return_5d"] = close.pct_change(5, fill_method=None)
    frame["return_20d"] = close.pct_change(20, fill_method=None)
    frame["sma_gap_20"] = close / frame["sma_20"] - 1
    frame["sma_gap_50"] = close / frame["sma_50"] - 1
    frame["ema_gap_12"] = close / frame["ema_12"] - 1
    frame["ema_gap_26"] = close / frame["ema_26"] - 1
    frame["macd_pct"] = frame["macd"] / close
    frame["atr_pct"] = frame["atr_14"] / close
    frame["bb_width_pct"] = (frame["bb_upper_20"] - frame["bb_lower_20"]) / frame["bb_middle_20"]
    frame["volume_ratio_20"] = frame["volume"] / frame["volume_sma_20"].replace(0, np.nan)
    frame["obv_change_5d"] = frame["obv"].pct_change(5, fill_method=None)
    features = feature_columns or DEFAULT_FEATURES
    missing = sorted(set(features).difference(frame.columns))
    if missing:
        raise ValueError(f"Unknown feature columns: {', '.join(missing)}")
    result = frame[["timestamp", "close", *features]].copy()
    result[features] = result[features].replace([np.inf, -np.inf], np.nan)
    return result


def build_return_dataset(
    ohlcv: pd.DataFrame,
    horizon: int = 5,
    feature_columns: list[str] | None = None,
    annualization_periods: int = 252,
) -> ReturnDataset:
    """Build features at t and forward close-to-close return from t to t+h.

    The label is shifted backward into row t, while every feature uses data no later
    than t. The final `horizon` rows have no label and are removed.
    """
    if not isinstance(horizon, int) or horizon < 1:
        raise ValueError("horizon must be a positive integer")
    feature_frame = build_feature_matrix(ohlcv, feature_columns, annualization_periods)
    close = pd.to_numeric(feature_frame["close"], errors="coerce").reset_index(drop=True)
    target = close.shift(-horizon) / close - 1.0
    features = list(feature_columns or DEFAULT_FEATURES)
    valid = feature_frame[features].notna().all(axis=1) & target.notna()
    X = feature_frame.loc[valid, features].astype(float)
    y = target.loc[valid].astype(float)
    timestamps = feature_frame.loc[valid, "timestamp"]
    if len(X) == 0:
        raise ValueError("Insufficient valid history for the selected features and horizon")
    return ReturnDataset(X.reset_index(drop=True), y.reset_index(drop=True),
                         timestamps.reset_index(drop=True), horizon, tuple(features))
