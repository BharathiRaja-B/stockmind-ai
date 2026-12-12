# StockMind AI

StockMind AI is a modular market-intelligence and quantitative research platform. It is designed to collect market data, calculate indicators, train and evaluate forecasting models, run historical strategy simulations, and explain results. It does **not** place trades or guarantee investment outcomes.

> Current status: Phases 1–14 have implementation artifacts. The second independent audit reran the backend suite (66 passing tests), compiled Python modules, and parsed Docker Compose configuration. It also fixed two correctness defects: existing market bars are now refreshed when providers revise them, and backdated portfolio transactions are validated against the full chronological ledger. Docker image startup, PostgreSQL service integration, frontend production build, and live external-provider connectivity remain unverified in this environment; see `docs/PHASE-14.md` and `docs/SECOND-AUDIT.md`. Historical OHLCV data can be fetched through the Yahoo Finance adapter, validated, and stored in PostgreSQL. A causal technical-indicator engine calculates trend, momentum, volatility, and volume features. No fabricated market prices or forecasts are displayed.

## Architecture

- `backend/`: FastAPI service, provider adapters, OHLCV validation/ingestion, SQLAlchemy persistence models, API routes, and tests.
- `frontend/`: React + TypeScript + Vite dashboard, Tailwind CSS, Recharts and Lightweight Charts dependencies.
- `docs/`: architecture and implementation notes.
- PostgreSQL: primary relational store. Redis remains optional and will be introduced only when justified by caching needs.

### Planned backend boundaries

`providers -> ingestion/validation -> storage -> feature engineering -> model training/evaluation -> predictions/signals -> API`

Provider adapters will normalize source-specific data into a common OHLCV contract. Data records will carry source, retrieval time, exchange timestamp, and freshness classification (historical/delayed/real-time). Forecasts will be persisted with model version, training cutoff, horizon, and uncertainty metadata.

## Requirements

- Python 3.11+
- Node.js 20+
- Docker Desktop or Docker Engine with Compose

## Environment setup

```bash
cp .env.example .env
```

Change the local database password in `.env` before exposing services beyond localhost. Never commit `.env` or provider credentials.

## Run the backend locally

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs  
Health: http://localhost:8000/api/health

## Run the frontend

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal (normally http://localhost:5173).

## Run with Docker

1. Copy `.env.example` to `.env`.
2. Generate independent secrets for `POSTGRES_PASSWORD` and `JWT_SECRET_KEY` (at least 32 characters for the JWT secret).
3. Update `DATABASE_URL` so its password matches `POSTGRES_PASSWORD`.
4. Run:

```bash
docker compose up --build
```

The API container runs `alembic upgrade head` before starting Uvicorn. PostgreSQL readiness is checked before API startup. The frontend is built into a static Nginx image and served at `http://localhost:8080`; for development, you can still run `cd frontend && npm install && npm run dev`.

For direct local backend execution, set `DATABASE_URL` to use `localhost` rather than the Compose hostname `db`. For an existing Phase 1–12 database, back it up first. The Phase 13 migration adds nullable ownership columns and preserves existing records as unclaimed legacy data; those records are not exposed to newly registered accounts. New portfolios and assistant conversations are assigned to the authenticated user.

## Tests

```bash
cd backend
pip install -e ".[dev]"
pytest -q
python scripts/preflight.py
```

## Development phases

1. Architecture and project setup — initialized.
2. Market data collection, provider adapters, validation, PostgreSQL persistence — implemented; see `docs/PHASE-2.md`.
3. Technical indicators and leakage-safe feature engineering — implemented; see `docs/PHASE-3.md`.
4. Extensible ML engine, leakage-aware return datasets, baseline/optional models, artifacts, metrics, and model API — implemented; see `docs/PHASE-4.md`.
5. Purged expanding-window walk-forward evaluation for tabular models, baseline comparisons, candidate eligibility gates, and persisted training history — implemented; see `docs/PHASE-5.md`.
6. Eligible-model inference, persisted forecasts, and empirical out-of-sample residual intervals — implemented; see `docs/PHASE-6.md`.
7. Rule-based research signals with explicit risk controls.
8. Backtesting with costs, slippage assumptions, and chronological execution.
9. Complete dashboard and interactive charts.
10. News and sentiment with source attribution, deduplication, event tagging, and optional local FinBERT — implemented; see `docs/PHASE-10.md`.
11. Grounded AI assistant using stored application data — implemented; see `docs/PHASE-11.md`.
12. Portfolio ledger, valuation, historical risk, watchlists, and portfolio-aware assistant retrieval — implemented; see `docs/PHASE-12.md`.
13. JWT authentication, per-user portfolio/assistant authorization, Alembic migrations, readiness checks, and Dockerized frontend/API/DB deployment configuration — implemented; see `docs/PHASE-13.md` and `docs/PHASE-14.md` for audit results.
14. End-to-end API acceptance suite, deployment preflight checks, and CORS/release hardening — implemented; Docker/PostgreSQL/frontend production release gates remain outstanding.

## Market data API (Phase 2)

After starting the API and PostgreSQL, sync historical data and query it:

```bash
curl -X POST 'http://localhost:8000/api/market/sync?symbol=RELIANCE&exchange=NSE&period=1y&interval=1d'
curl 'http://localhost:8000/api/market/stocks/RELIANCE/history?interval=1d&limit=100'
curl 'http://localhost:8000/api/market/stocks'
```

The Yahoo Finance adapter supports NSE (`.NS`), BSE (`.BO`), and US ticker symbols. Its output is labeled `historical`, never `real_time`. Provider coverage and intraday retention vary. See `docs/PHASE-2.md` for supported intervals, limitations, and API details.

## Financial-data and model integrity rules

- No provider is described as real-time unless its contract and timestamps establish that status.
- No fabricated prices, news, predictions, or performance metrics.
- No random train/test split for time-series evaluation.
- Every model comparison must use chronological out-of-sample results.
- Corporate actions, exchange calendars, missing sessions, and transaction costs must be handled explicitly.
- Model confidence is not a probability of profit.
- The application provides research outputs only; it does not execute trades.

## Troubleshooting

- If port `5432` or `8000` is occupied, change the host-side port mapping in `docker-compose.yml`.
- If PostgreSQL does not become healthy, inspect `docker compose logs db` and verify the credentials in `.env`.
- If Python dependencies fail, verify Python 3.11+ and recreate the virtual environment.
- If the frontend fails to resolve packages, verify Node.js 20+ and run `npm install` inside `frontend/`.


## Technical indicators API (Phase 3)

Sync historical data first, then request indicators calculated from the stored OHLCV series:

```bash
curl 'http://localhost:8000/api/market/stocks/RELIANCE/indicators?exchange=NSE&interval=1d&limit=500'
```

The response includes the full indicator time series, latest available values, provider/freshness metadata, and a methodology note. Warm-up observations are `null` until sufficient history exists. Supported indicators and calculation assumptions are documented in `docs/PHASE-3.md`.


## Machine learning API (Phase 4)

List supported model adapters and train one experimental model against stored history:

```bash
curl http://localhost:8000/api/models
curl -X POST 'http://localhost:8000/api/models/train' \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","horizon":5,"model_name":"random_forest"}'
```

The training endpoint uses a chronological holdout and saves versioned artifacts under `backend/artifacts/`. Install optional extras for XGBoost/LightGBM, ARIMA, or LSTM/GRU. See `docs/PHASE-4.md` for installation and limitations.


## Automated model evaluation API (Phase 5)

Evaluate a candidate with purged expanding-window folds (the purge gap equals the forward-return horizon):

```bash
curl -X POST 'http://localhost:8000/api/models/evaluate' \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","horizon":5,"model_name":"random_forest","n_splits":5,"min_improvement":0.02}'
curl 'http://localhost:8000/api/models/history?symbol=RELIANCE&horizon=5&limit=50'
```

Only eligible tabular candidates are saved as full-data artifacts. The gate compares out-of-sample error with a zero-return baseline and checks directional accuracy; it is a research filter, not proof of profitability. ARIMA/LSTM/GRU need dedicated sequence-aware walk-forward implementations and are intentionally not accepted by this endpoint yet. See `docs/PHASE-5.md`.


## Prediction API (Phase 6)

A forecast is generated only when an eligible artifact exists for the exact stock, interval, and horizon. First evaluate a candidate using the Phase 5 endpoint, then request a forecast:

```bash
curl -X POST 'http://localhost:8000/api/models/predict' \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","horizon":5}'
curl 'http://localhost:8000/api/models/predictions?symbol=RELIANCE&horizon=5'
```

Forecast intervals are derived from empirical residual quantiles from chronological out-of-sample folds and are returned only when at least 30 calibration observations exist. They are approximate, may not maintain nominal coverage under market regime changes, and are not probabilities of profit. A missing eligible artifact or unavailable calibration is reported explicitly; no fallback or fabricated forecast is produced.

## Phase 7 — Research Signal Engine

The signal engine combines causal technical indicators with a stored, eligible model forecast. It produces BUY, SELL, HOLD, or AVOID research classifications, explains indicator contributions, and calculates ATR-based reference entry/stop/target levels when a directional setup qualifies. Generate a forecast first, then call `POST /api/signals/generate`; retrieve prior outputs with `GET /api/signals`. The engine never places trades. See `docs/PHASE-7.md` for methodology and limitations.

## Phase 8 — Backtesting API

Run a daily historical simulation using stored market data:

```bash
curl -X POST 'http://localhost:8000/api/backtest' \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","start":"2024-01-01T00:00:00Z","end":"2025-12-31T23:59:59Z","strategy":"sma_crossover","initial_capital":100000,"transaction_cost_bps":10,"slippage_bps":5,"position_fraction":1.0,"fast_window":20,"slow_window":50}'
curl 'http://localhost:8000/api/backtest/history?symbol=RELIANCE&limit=20'
```

Phase 8 currently supports daily-bar `sma_crossover` and `buy_and_hold` strategies. Signals use completed closes and execute at the next bar open, with configurable transaction costs and slippage. Runs are persisted in `backtest_results`. Intraday, short-selling, leverage, taxes, liquidity/market impact, corporate-action verification, survivorship-bias correction, and benchmark-relative analysis are not yet implemented. See `docs/PHASE-8.md` before interpreting results.

## Phase 9 — Frontend Dashboard

The React + TypeScript frontend is connected to the FastAPI backend. It includes market overview, stock explorer and historical sync, technical indicators, eligible-model forecasts, model evaluation, backtesting, portfolio management, news and sentiment, and the grounded AI assistant. Phase 13 adds a login/register gate and bearer-token handling for protected APIs.

Frontend setup:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Set `VITE_API_BASE_URL` to the FastAPI base URL (default `http://localhost:8000/api`). See `docs/PHASE-9.md` for implementation notes and verification status.


## Phase 10 — News & Sentiment Intelligence

Discover and persist company-related news headlines through the public GDELT DOC API. The ingestion flow deduplicates per symbol, stores source URLs and timestamp semantics, and attaches transparent headline sentiment. GDELT timestamps are first-seen times, not verified publisher timestamps. The default classifier is a financial lexicon baseline; optional local FinBERT can be enabled only when its weights are already cached.

```bash
curl -X POST 'http://localhost:8000/api/news/sync?symbol=RELIANCE&company_name=Reliance%20Industries&limit=25'
curl 'http://localhost:8000/api/news?symbol=RELIANCE&limit=50'
curl 'http://localhost:8000/api/news/sentiment/RELIANCE'
```

See `docs/PHASE-10.md` for provider limitations, sentiment configuration, and interpretation guidance.

## Phase 11 — AI Stock Market Assistant

The assistant is now available at `POST /api/assistant/chat` and in the **AI assistant** dashboard page.
It retrieves application records before answering: stored daily OHLCV, causal technical indicators,
model forecasts, research signals, model evaluation history, stored news and backtest summaries.
It labels stored market observations as historical/delayed/realtime according to the stored provider
status; it never assumes that the latest stored close is a live quote. Forecasts/signals are marked
stale when their source timestamp does not match the latest stored daily bar.

### LLM configuration

The default `LLM_PROVIDER=none` mode is intentionally safe: it can return factual snapshots from the
application database and explain a small set of financial concepts, but it does not pretend to be an
LLM. To enable natural-language synthesis, configure an OpenAI-compatible chat-completions endpoint:

```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=your-model-name
LLM_API_KEY=your-secret-key
LLM_TIMEOUT_SECONDS=45
```

The adapter also works with compatible gateways/providers (for example OpenRouter or Groq) and local
OpenAI-compatible endpoints such as Ollama. Set `LLM_BASE_URL`, `LLM_MODEL` and the key as required by
your provider. Never commit `.env` or API credentials. When an external LLM is enabled, the user's
prompt and the selected retrieved StockMind records are sent to that configured provider. The app
never returns the API key from its status endpoint.

### Assistant API

- `GET /api/assistant/status` — reports whether LLM mode is configured without exposing secrets.
- `POST /api/assistant/chat` — submits a message, up to two optional symbols, exchange, explanation
  mode (`beginner` or `analyst`) and optional `conversation_id`.
- `GET /api/assistant/conversations/{conversation_id}` — retrieves persisted conversation messages.

Example:

```json
{
  "message": "Explain the latest RSI and forecast uncertainty.",
  "symbols": ["RELIANCE"],
  "exchange": "NSE",
  "mode": "beginner"
}
```

The response includes the answer, conversation ID, provider/model status, retrieved source records,
and a research-only disclaimer. The assistant does not place trades or provide personalized
investment advice. Retrieved publisher headlines are treated as untrusted data and are not allowed
to override assistant instructions.


## Portfolio management (Phase 12)

The portfolio module records manual BUY/SELL transactions and computes long-only positions using weighted-average cost. Latest stored daily closes are used as valuation marks; missing marks remain unavailable. Foreign-currency holdings are not converted into the portfolio base currency. See `docs/PHASE-12.md` for endpoints, accounting assumptions, and limitations.

**Security:** Phase 13 adds JWT authentication and per-user isolation for portfolios and assistant conversations. The current MVP still lacks account recovery, refresh-token revocation, rate limiting, and a hardened cookie-based session architecture; do not treat it as fully production-ready for public internet exposure.


## Phase 13 — Authentication, migrations and deployment hardening

- Register/login with Argon2id password hashes and signed JWT access tokens.
- All market/model/news/backtest/signal APIs require bearer authentication; health and readiness endpoints remain public.
- Portfolio and assistant conversation records are scoped to the authenticated user. Existing Phase 1–12 portfolios/conversations remain unclaimed (`owner_id IS NULL`) and are intentionally not visible to new accounts.
- Alembic migration bootstraps a fresh schema and adds ownership columns to an existing Phase 1–12 schema without deleting user data.
- `GET /api/health` is a liveness check; `GET /api/ready` verifies database connectivity.
- Docker Compose builds the React frontend and Nginx image, starts PostgreSQL and the API with health checks, and requires explicit database and JWT secrets; production settings reject the development JWT secret and wildcard CORS.

### Authentication API

```bash
curl -X POST http://localhost:8000/api/auth/register -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"use-a-long-password-12"}'
curl -X POST http://localhost:8000/api/auth/login -H 'Content-Type: application/json' -d '{"email":"you@example.com","password":"use-a-long-password-12"}'
curl http://localhost:8000/api/auth/me -H 'Authorization: Bearer YOUR_ACCESS_TOKEN'
```

The frontend presents a login/register gate and stores the access token in browser local storage. This is suitable for a local MVP; for a public production deployment, prefer secure HttpOnly cookies or a hardened BFF, add login/register rate limiting, email verification, password reset, refresh-token rotation/revocation, HTTPS, secrets management, and an explicit account recovery process. JWT logout in the current MVP is client-side token removal; tokens remain valid until expiry.

### Migrations and tests

```bash
cd backend
alembic upgrade head
pytest -q
```

Do not use `Base.metadata.create_all()` as a production migration strategy. Back up the database before applying migrations.


## Deploy to Render

A Render Blueprint is included at the repository root (`render.yaml`). It creates:

- `stockmind-ai-api`: FastAPI service in Singapore, using the Python runtime.
- `stockmind-ai-web`: React static site served over Render's CDN.
- `stockmind-ai-db`: managed PostgreSQL 16 database in Singapore.
- A 1 GB persistent disk mounted at `/var/data` for versioned ML model artifacts.

### Deployment steps

1. Push this repository to a GitHub repository that your Render account can access.
2. In Render, choose **New → Blueprint** and connect that repository.
3. Render reads `render.yaml`; review the services and costs before applying.
4. Apply the Blueprint. Render generates `JWT_SECRET_KEY` and injects the PostgreSQL connection string.
5. Wait for the API and static-site deploys to complete. The API health check is `/api/ready`.
6. Open `https://stockmind-ai-web.onrender.com`, register a user, then synchronize a stock's historical data.

The frontend uses `https://stockmind-ai-api.onrender.com/api` as its API base URL, and the API CORS allowlist is restricted to the deployed frontend origin. If you change either Render service name, update both values in `render.yaml` before deploying.

### Render cost and free-tier limitations

The included Blueprint intentionally uses a Starter API service plus a Basic 256 MB PostgreSQL database and a 1 GB persistent disk. Render's current published pricing lists Starter web services at approximately USD 7/month, Basic 256 MB Postgres at approximately USD 6/month, and persistent disks at USD 0.25/GB/month. The static frontend is free. Confirm current prices and taxes in your Render dashboard before applying the Blueprint.

This avoids Render's Free Postgres 30-day expiration and preserves trained model artifacts across deploys. The API's Starter instance does not spin down like a Free web service. This is a low-resource initial deployment, not a high-availability production configuration.

### Optional LLM configuration

The deployment starts in `LLM_PROVIDER=none` mode so it does not require a paid LLM key. To enable a compatible provider later, set `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY` in the API service's Render environment settings. Never put secrets in `render.yaml` or frontend variables.

### Deployment verification

After deployment, verify:

- `https://stockmind-ai-api.onrender.com/api/health` returns `status: ok`.
- `https://stockmind-ai-api.onrender.com/api/ready` returns `status: ready` and `database: connected`.
- The frontend loads and registration/login work.
- Market synchronization stores real provider data and labels its freshness correctly.
- A model can be evaluated and its artifact is written under `/var/data/stockmind-artifacts`.

Do not consider the deployment complete until these live checks pass. The local automated tests do not substitute for Render deployment verification.


## Phase 15 — Daily automated research

The Render API service can run a background research scan once every 24 hours. It starts one minute after API startup and uses the configured watchlist. For each instrument it:

1. Synchronizes up to five years of daily Yahoo Finance OHLCV history.
2. Skips instruments without at least 260 observations.
3. Evaluates Ridge, Extra Trees and Gradient Boosting using the existing purged chronological walk-forward gate. It does not promote a model unless it beats the zero-return MAE baseline and achieves directional accuracy above 50%.
4. Selects the eligible candidate with the lowest out-of-sample MAE, then generates a five-trading-day forecast and rule-based research classification.
5. Stores the forecast, supporting metrics, timestamp and any BUY/HOLD/SELL/AVOID assessment. No broker connection or order placement exists.

The initial watchlist is `RELIANCE:NSE,TCS:NSE,INFY:NSE,HDFCBANK:NSE,ITC:NSE`. Change `STOCKMIND_WATCHLIST` in Render API environment settings to a comma-separated list of `SYMBOL:EXCHANGE` pairs. Set `STOCKMIND_AUTOMATION_ENABLED=false` to disable the scheduler. `GET /api/automation/status` reports scheduler state and is authenticated. The frontend's **Daily opportunities** page displays the stored assessments.

**Operational constraints:** this first implementation runs inside the single Render API process, so keep the API service at one instance to avoid duplicate scans. The schedule is an interval from process startup, not an exchange-calendar-aware market-open scheduler. Yahoo Finance is a research/prototyping source and may be delayed, incomplete or rate-limited. The watchlist is intentionally limited; this does not scan every listed security. If no model passes validation, StockMind publishes no forecast for that instrument. The system never places orders.
