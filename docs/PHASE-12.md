# Phase 12 — Portfolio Management

## Implemented

- Multiple named portfolios with a configurable base currency.
- Append-only manual BUY/SELL transaction ledger with quantity, execution price, fees, timestamp and notes.
- Long-only position validation: a SELL cannot exceed the recorded quantity.
- Weighted-average cost accounting. Buy fees are added to cost basis; sell fees reduce proceeds.
- Realized and unrealized P&L, latest stored-close valuation, position allocation and transaction history.
- Missing market prices remain `null`; no synthetic or fallback price is used.
- Foreign-currency holdings are displayed in their native currency and excluded from base-currency totals because FX conversion is not implemented.
- Historical risk estimates: annualized volatility, Sharpe, Sortino, max drawdown and correlation matrix, requiring at least 20 aligned daily return observations.
- Portfolio-specific watchlists, including latest stored close and latest available prediction/signal summaries.
- Portfolio-aware assistant retrieval for explicit holdings, allocation, and risk questions.
- Grounded AI assistant retrieval for explicit portfolio/holdings questions.

## API

- `POST /api/portfolio` — create a portfolio (`name`, `base_currency`).
- `GET /api/portfolio` — list portfolios and summaries.
- `GET /api/portfolio/{portfolio_id}` — portfolio detail and holdings.
- `PATCH /api/portfolio/{portfolio_id}` — update name/base currency.
- `DELETE /api/portfolio/{portfolio_id}` — delete a portfolio and its ledger/watchlist.
- `POST /api/portfolio/{portfolio_id}/transactions` — record BUY or SELL.
- `GET /api/portfolio/{portfolio_id}/transactions` — transaction history.
- `GET /api/portfolio/{portfolio_id}/risk?lookback=252` — historical risk estimates.
- `GET /api/portfolio/{portfolio_id}/watchlist` — list watchlist.
- `POST /api/portfolio/{portfolio_id}/watchlist` — add a stored instrument.
- `DELETE /api/portfolio/{portfolio_id}/watchlist/{item_id}` — remove a watchlist item.

Transactions require an instrument already present in `stocks`; sync its market data first. Timestamps without timezone are interpreted as UTC.

## Accounting and risk assumptions

- Positions are long-only and reconstructed chronologically from the transaction ledger.
- Cost basis uses weighted-average cost, not FIFO or tax-lot accounting. This is a portfolio research convention and may differ from local tax rules or broker statements.
- Current marks are the latest stored daily OHLCV close. They are historical/delayed provider observations, not executable quotes or real-time prices.
- Risk metrics use aligned daily close-to-close returns and current portfolio market-value weights held constant over the lookback. They are descriptive historical estimates, not forecasts.
- Risk metrics are unavailable when any priced holding lacks sufficient aligned history or fewer than 20 aligned observations remain.
- Total return uses realized plus unrealized P&L divided by net base-currency cash contributions (buy outflows less net sell proceeds); it is unavailable when net contributions are non-positive.
- Sector allocation is not calculated because sector classification metadata is not yet maintained.
- No FX rates, dividends, corporate-action adjustments to the ledger, tax calculations, broker reconciliation, or trade execution are included in this phase.

## Security

Phase 12 originally introduced portfolio records before user accounts existed. Phase 13 adds authentication and owner scoping. On upgrade, existing Phase 1–12 portfolios remain unclaimed (`owner_id IS NULL`) and are not exposed to newly registered accounts. New portfolios are assigned to their authenticated owner. See `docs/PHASE-13.md` for the security model and remaining production work.

## Verification

`pytest -q` in `backend/`: **52 passed**. Tests cover weighted-average cost and fees, oversell rejection in ledger reconstruction, stored-close valuation, missing-price handling, insufficient risk history, API registration, and portfolio retrieval by the offline AI assistant.

Frontend production build was not run in this environment because npm dependency installation timed out. Run `npm install` and `npm run build` from `frontend/` in the target development environment.
