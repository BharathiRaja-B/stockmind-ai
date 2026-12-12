# Phase 9 — Frontend Dashboard

## Delivered

- Replaced the initial static shell with a responsive React + TypeScript research workspace.
- Added navigation for Overview, Stock Explorer, Technical Analysis, AI Predictions, Model Laboratory, Backtesting, Portfolio, News & Sentiment, AI Assistant, and Settings.
- Connected the frontend to existing FastAPI endpoints for health, stored instruments, OHLCV history, indicators, model forecasts, model evaluation history, signal generation, and backtesting.
- Added historical data synchronization from the Stock Explorer and overview.
- Added an OHLCV closing-price chart, stored-instrument search, indicator cards, model evaluation history, forecast request, and backtest form.
- Clearly marks portfolio, news, and assistant modules as not yet implemented; no fabricated figures or content are displayed.
- Added responsive mobile navigation and environment-based API configuration (`VITE_API_BASE_URL`).

## Data integrity behavior

- The dashboard reads prices only from the backend's stored OHLCV endpoint.
- Price history is labelled with the provider's stored data status; it is not labelled live.
- Prediction requests use the existing eligible-artifact endpoint. Missing eligible models surface the API error.
- Model availability is not presented as trained-model availability.
- No portfolio, news, sentiment, or AI-answer demo values are generated.

## Run

Backend (from `backend/`):

```bash
python -m pip install -e '.[dev]'
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Frontend (from `frontend/`):

```bash
npm install
cp .env.example .env
npm run dev
```

Open `http://localhost:5173`. The backend must be available at the URL configured by `VITE_API_BASE_URL`.

## Verification

- Backend regression suite: **30 passed**.
- Frontend production build: **not verified in this execution environment** because npm dependency installation did not complete before the execution timeout. Run `npm install && npm run build` in a network-enabled development environment before deployment.

## Known limitations

- This phase is a real API-connected frontend, but authentication and user-specific authorization are not implemented yet.
- Portfolio management, news ingestion/sentiment, and the grounded LLM assistant remain planned modules and are intentionally labelled as such.
- Dashboard data is limited to instruments already stored in the database. Use Stock Explorer to request historical data.
