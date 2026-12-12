# Phase 6 — Prediction Engine

## Implemented

- Forecasts use only the latest causal feature row and a versioned artifact that passed the Phase 5 out-of-sample eligibility gate.
- Artifact selection is scoped to the exact stock, exchange, interval, and prediction horizon. The most recently evaluated eligible artifact is selected; callers can optionally request a model family.
- Forecast outputs include expected forward return, implied reference-price forecast, bullish/bearish/neutral classification, model/version provenance, source timestamp, and source freshness label.
- Prediction records are persisted in `stock_predictions` and can be queried through the prediction-history endpoint.
- Approximate 90% prediction intervals use the 5th and 95th percentiles of signed residuals from chronological out-of-sample walk-forward folds. Intervals are withheld when fewer than 30 out-of-sample calibration observations exist.
- Latest feature generation is shared with supervised dataset feature generation, including the current unlabeled observation. The prediction path does not use a target label or future observation.
- Artifact paths are constrained to the backend artifact directory.

## API

### Create a forecast

`POST /api/models/predict`

```json
{
  "symbol": "RELIANCE",
  "exchange": "NSE",
  "interval": "1d",
  "horizon": 5,
  "model_name": "random_forest",
  "neutral_band": 0.0025
}
```

`model_name` is optional. If omitted, the latest eligible artifact for the requested stock/interval/horizon is selected. A `409` response means no eligible model exists; evaluate a candidate first with `POST /api/models/evaluate`.

### Prediction history

`GET /api/models/predictions?symbol=RELIANCE&horizon=5&limit=50`

## Methodology and limitations

- Target: forward close-to-close return over the requested number of stored observations.
- The point forecast is converted to a price using the latest stored close as the reference price.
- Direction uses a configurable neutral band (default ±0.25% return).
- The interval is an empirical residual interval, not a formal guarantee of 90% future coverage. Residual distribution shifts, changing volatility, and market regimes can invalidate its nominal coverage.
- `uncertainty_return_std` describes historical out-of-sample residual dispersion; it is not a probability of profit or confidence that a trade will succeed.
- Stored source data status is preserved. Yahoo Finance history remains historical data and is never represented as real-time.
- No eligible model, missing artifact, invalid feature row, non-finite output, or non-positive implied price results in an explicit error. The service does not fabricate a forecast.
- This phase does not generate entries, stops, targets, or execute trades; those belong to later research-signal and backtesting phases.

## Verification

- Backend test suite: 21 passed.
- Python compilation: passed.
- OpenAPI route registration: `/api/models/predict` and `/api/models/predictions` verified.
- Live PostgreSQL and live market-provider integration were not exercised in this environment.
