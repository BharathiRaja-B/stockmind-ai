# Phase 2 — Market data infrastructure

## Implemented

- Provider contract in `backend/app/providers/base.py` so providers can be replaced without changing ingestion logic.
- Yahoo Finance adapter in `backend/app/providers/yahoo.py` for historical OHLCV research data.
- NSE and BSE symbol mapping (`.NS` and `.BO`); US symbols pass through unchanged.
- SQLAlchemy `Stock` and `MarketBar` persistence models with unique bar keys and query indexes.
- OHLCV validation: finite positive prices, internally consistent high/low values, non-negative volume, timestamp ordering, and duplicate timestamp removal.
- Idempotent historical sync: existing `(stock, interval, timestamp)` records are skipped.
- API routes to list locally stored stocks, retrieve stored history, and sync a symbol's history.
- Explicit provider, retrieval timestamp, interval, and `historical` freshness label are persisted and returned.

## API examples

Sync one year of daily Reliance history:

```bash
curl -X POST 'http://localhost:8000/api/market/sync?symbol=RELIANCE&exchange=NSE&period=1y&interval=1d'
```

Read stored history:

```bash
curl 'http://localhost:8000/api/market/stocks/RELIANCE/history?exchange=NSE&interval=1d&limit=100'
```

List stocks already stored:

```bash
curl 'http://localhost:8000/api/market/stocks'
```

Supported exchanges at the API boundary: NSE, BSE, NYSE, NASDAQ. Supported intervals are `1d`, `1wk`, `1mo`, `1h`, `30m`, `15m`, `5m`, and `1m`, subject to the provider's retention and availability rules. Yahoo Finance is a prototyping/research source; it is not represented as an exchange-authorized real-time feed. The current adapter returns historical data only.

## Run

Install the backend including its market-data dependency:

```bash
cd backend
pip install -e '.[dev]'
```

Start PostgreSQL and the API from the repository root:

```bash
docker compose up --build
```

The first sync writes the stock and historical bars to PostgreSQL. The API creates missing `stocks` and `market_bars` tables at startup for this MVP phase. A formal Alembic migration workflow is required before production schema evolution; `create_all` only creates missing tables and does not migrate existing columns. Do not manually alter a production schema.

## Limitations and safeguards

- Yahoo Finance coverage, symbol mapping, intraday retention, adjustments, and rate limits are controlled by the upstream provider and can change.
- A successful HTTP request does not guarantee that a requested instrument or interval is available.
- No real-time market feed is implemented.
- No automatic corporate-action adjustment policy is applied yet. Raw provider OHLCV values are retained as returned (`auto_adjust=False`).
- Duplicate bars are skipped rather than silently overwritten. Provider corrections/revisions need an explicit reconciliation policy.
- Exchange calendars and holiday-aware completeness checks are not yet implemented; absence of a bar must not be interpreted as a zero-price session.
- This phase does not produce indicators, forecasts, recommendations, or trades.
