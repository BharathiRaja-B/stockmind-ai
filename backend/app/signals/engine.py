"""Transparent, rule-based research signal engine. It never places orders."""
from __future__ import annotations

import math
import pandas as pd

from app.features.indicators import calculate_indicators


def _finite(value: object) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def generate_signal(
    ohlcv: pd.DataFrame,
    prediction: dict | None,
    *,
    min_risk_reward: float = 1.5,
    neutral_band: float = 0.002,
) -> dict:
    """Create a research classification from causal indicators and a validated forecast.

    Requires at least 220 daily observations so the long-term trend and ATR are available.
    Prediction is mandatory: absence of an eligible forecast produces AVOID, not a guess.
    """
    if len(ohlcv) < 220:
        raise ValueError("At least 220 OHLCV observations are required for signal analysis.")
    data = calculate_indicators(ohlcv)
    latest = data.iloc[-1]
    required = ["sma_20", "sma_50", "sma_200", "macd", "macd_signal", "adx_14",
                "rsi_14", "atr_14", "volume_sma_20"]
    missing = [name for name in required if not _finite(latest.get(name))]
    if missing:
        raise ValueError(f"Insufficient indicator history: {', '.join(missing)}")

    close = float(latest.close)
    atr = float(latest.atr_14)
    if close <= 0 or atr <= 0:
        raise ValueError("Invalid reference price or ATR; signal cannot be calculated.")

    reasons: dict[str, dict] = {}
    score = 0.0
    def add(name: str, points: float, detail: str) -> None:
        nonlocal score
        score += points
        reasons[name] = {"points": points, "observation": detail}

    if close > float(latest.sma_200) and float(latest.sma_20) > float(latest.sma_50):
        add("moving_averages", 2, "Price is above SMA200 and SMA20 is above SMA50.")
    elif close < float(latest.sma_200) and float(latest.sma_20) < float(latest.sma_50):
        add("moving_averages", -2, "Price is below SMA200 and SMA20 is below SMA50.")
    else:
        add("moving_averages", 0, "Moving-average structure is mixed.")

    if float(latest.macd) > float(latest.macd_signal):
        add("macd", 1, "MACD is above its signal line.")
    else:
        add("macd", -1, "MACD is below its signal line.")

    rsi = float(latest.rsi_14)
    if 50 <= rsi < 70:
        add("rsi", 1, f"RSI is {rsi:.1f}, showing positive but not extreme momentum.")
    elif 30 < rsi < 50:
        add("rsi", -1, f"RSI is {rsi:.1f}, showing weak momentum.")
    elif rsi >= 70:
        add("rsi", -1, f"RSI is {rsi:.1f}; overbought conditions increase reversal risk.")
    else:
        add("rsi", 0, f"RSI is {rsi:.1f}; oversold conditions are not treated as a buy by themselves.")

    adx = float(latest.adx_14)
    add("adx", 0.5 if adx >= 20 else 0, f"ADX is {adx:.1f}; trend strength {'is established' if adx >= 20 else 'is weak or unconfirmed'}.")

    vol_sma = float(latest.volume_sma_20)
    volume_ratio = float(latest.volume) / vol_sma if vol_sma > 0 else 0.0
    if volume_ratio >= 1.2:
        add("volume", 0.5 if score >= 0 else -0.5, f"Volume is {volume_ratio:.2f}x its 20-period average.")
    else:
        add("volume", 0, f"Volume is {volume_ratio:.2f}x its 20-period average; no confirmation.")

    if not prediction:
        return _avoid(close, score, reasons, "No eligible model prediction is available for this stock and horizon.")
    predicted_return = prediction.get("predicted_return")
    direction = str(prediction.get("direction", "")).lower()
    if not _finite(predicted_return) or direction not in {"bullish", "bearish", "neutral"}:
        return _avoid(close, score, reasons, "Prediction is missing required validated return/direction fields.")
    predicted_return = float(predicted_return)
    if not -1 < predicted_return < 5:
        return _avoid(close, score, reasons, "Prediction is outside the permitted sanity bounds.")
    if direction == "bullish" and predicted_return > neutral_band:
        add("model_forecast", 2, f"Validated model forecasts {predicted_return * 100:.2f}% return ({direction}).")
    elif direction == "bearish" and predicted_return < -neutral_band:
        add("model_forecast", -2, f"Validated model forecasts {predicted_return * 100:.2f}% return ({direction}).")
    else:
        add("model_forecast", 0, f"Model forecast is neutral or inside the {neutral_band * 100:.2f}% neutral band.")

    # Risk levels are ATR-based and are research reference levels, not guaranteed fills.
    if score >= 3.5:
        classification, side = "BUY", "long"
        entry_low, entry_high = close - 0.25 * atr, close + 0.10 * atr
        stop = entry_low - 1.5 * atr
        risk = entry_high - stop
        target1, target2 = entry_high + 1.5 * risk, entry_high + 2.5 * risk
    elif score <= -3.5:
        classification, side = "SELL", "short"
        entry_low, entry_high = close - 0.10 * atr, close + 0.25 * atr
        stop = entry_high + 1.5 * atr
        risk = stop - entry_low
        target1, target2 = entry_low - 1.5 * risk, entry_low - 2.5 * risk
    else:
        classification, side = "HOLD", "none"
        entry_low = entry_high = stop = target1 = target2 = risk_reward = None
        return {"classification": classification, "score": score, "reference_price": close,
                "entry_low": None, "entry_high": None, "stop_loss": None, "target_1": None,
                "target_2": None, "risk_reward": None, "rationale": reasons,
                "note": "Evidence is mixed or insufficient; no entry/exit levels are issued."}

    risk_reward = abs(target1 - entry_high) / risk if risk > 0 else 0
    if not math.isfinite(risk_reward) or risk_reward < min_risk_reward:
        return _avoid(close, score, reasons, "Proposed setup does not meet the minimum risk/reward threshold.")
    return {"classification": classification, "score": score, "reference_price": close,
            "entry_low": min(entry_low, entry_high), "entry_high": max(entry_low, entry_high),
            "stop_loss": stop, "target_1": target1, "target_2": target2,
            "risk_reward": risk_reward, "rationale": reasons,
            "note": f"Potential {side} research setup. Levels use ATR and do not model guaranteed execution."}


def _avoid(close: float, score: float, reasons: dict, note: str) -> dict:
    return {"classification": "AVOID", "score": score, "reference_price": close,
            "entry_low": None, "entry_high": None, "stop_loss": None, "target_1": None,
            "target_2": None, "risk_reward": None, "rationale": reasons, "note": note}
