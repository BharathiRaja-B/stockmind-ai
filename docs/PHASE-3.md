# Phase 3 — Technical Analysis and Feature Engineering

## Implemented

- SMA (20/50/200), EMA (12/26), MACD and MACD signal/histogram.
- Directional movement (+DI/-DI) and ADX (14).
- RSI (14), Stochastic %K/%D (14,3), and ROC (12).
- Bollinger Bands (20, 2), ATR (14), and annualized 20-period historical volatility.
- OBV, session-reset VWAP, and 20-period volume moving average.
- Input validation, chronological sorting, timestamp deduplication, and explicit null warm-up values.
- `GET /api/market/stocks/{symbol}/indicators` reads stored bars and returns the indicator series plus latest available values.

## Methodology and limitations

All calculations use only the current and prior OHLCV observations. Rolling windows are trailing windows. Warm-up periods remain null. The ADX and RSI use Wilder-style exponentially smoothed averages. Historical volatility uses log returns and a configurable annualization factor (252 by default). VWAP resets at each UTC calendar date; this is suitable as a basic intraday session VWAP, but daily bars provide only a one-bar session value and are not a substitute for exchange-session tick/interval data. No indicator is itself a buy/sell instruction.

## Run

From `backend/` install the project and start the API as described in the root README. Sync data before requesting indicators:

```bash
curl -X POST 'http://localhost:8000/api/market/sync?symbol=RELIANCE&exchange=NSE&period=2y&interval=1d'
curl 'http://localhost:8000/api/market/stocks/RELIANCE/indicators?exchange=NSE&interval=1d&limit=500'
```

## Tests

```bash
cd backend
pytest -q
```
