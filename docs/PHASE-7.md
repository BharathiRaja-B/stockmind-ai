# Phase 7 — Research Signal Engine

## Implemented

- Transparent rule-based scoring over SMA20/50/200, MACD, RSI, ADX and relative volume.
- Requires a stored prediction for the exact stock, interval and horizon; a missing/invalid forecast yields `AVOID`.
- BUY/SELL/HOLD/AVOID classifications with evidence and point contributions.
- ATR-derived entry zones, stop-loss and two target levels for directional setups.
- Configurable minimum risk/reward threshold (default 1.5:1).
- SQLAlchemy `trading_signals` persistence and signal-history endpoint.
- Rejects stale stored bars and forecasts calculated from an older source timestamp.
- No broker integration and no order execution.

## API

Generate a signal after synchronizing market history, evaluating a model, and creating a prediction:

`POST /api/signals/generate`

```json
{
  "symbol": "RELIANCE",
  "exchange": "NSE",
  "interval": "1d",
  "horizon": 5,
  "min_risk_reward": 1.5
}
```

History:

`GET /api/signals?symbol=RELIANCE&horizon=5&limit=50`

## Methodology and limitations

- Indicators are calculated causally from OHLCV observations available through the latest stored bar.
- This is a transparent heuristic, not a statistically calibrated probability model.
- ATR levels are reference levels and do not guarantee execution prices or fills.
- Current signal scoring is calibrated for daily-style bars; intraday use needs timeframe-specific thresholds and market-session handling before production use.
- The data freshness guard is a coarse safety check, not an exchange calendar. Market holiday/session-aware freshness is still required.
- No real-money trading is supported.
