# Phase 15 — Daily automated research workflow

## Delivered

- Configurable watchlist using `STOCKMIND_WATCHLIST` (`SYMBOL:EXCHANGE` pairs).
- Optional in-process background scheduler controlled by `STOCKMIND_AUTOMATION_ENABLED`.
- Daily historical data refresh (five years, daily bars) through the existing Yahoo Finance adapter.
- Automatic weekly model re-evaluation using Ridge, Extra Trees and Gradient Boosting.
- Existing purged walk-forward eligibility gate retained; rejected models do not produce predictions.
- Best eligible model selected by out-of-sample MAE, then used for a five-trading-day forecast.
- Stored forecast and rule-based BUY/HOLD/SELL/AVOID research signal with source timestamp and model evidence.
- Authenticated `GET /api/automation/status` endpoint.
- Frontend **Daily opportunities** page for scheduler state and stored assessments.

## Deployment configuration

Render API environment variables:

- `STOCKMIND_AUTOMATION_ENABLED=true`
- `STOCKMIND_WATCHLIST=RELIANCE:NSE,TCS:NSE,INFY:NSE,HDFCBANK:NSE,ITC:NSE`

The scheduler waits 60 seconds after process startup, runs one scan, then waits 24 hours between scans. Keep the API service at one instance; this implementation is not a distributed scheduler and does not use a database lock.

## Limitations and controls

- The watchlist is not a complete exchange universe.
- Yahoo Finance historical data is not guaranteed real-time or exchange-grade and may be rate-limited.
- Model validation is a conservative research filter, not evidence of profitability.
- If all candidate models are rejected, no forecast is generated for that instrument.
- Signals are research classifications; no order execution, brokerage integration or autonomous trading is implemented.
- This version uses an interval scheduler, not a market-calendar-aware scheduler. A process restart restarts the interval.
- Only one API instance should run the scheduler until distributed locking/queueing is implemented.

## Verification

Backend tests cover watchlist parsing and the existing API/model workflows. Deployment verification still requires checking `/api/automation/status` after the updated Render deployment and waiting for the first scheduled scan to complete.
