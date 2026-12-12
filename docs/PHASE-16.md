# Phase 16 — Instrument discovery foundation

This phase extends the existing `stocks` table into an instrument master without replacing existing market data. It adds searchable NSE/BSE directory endpoints and an authenticated CSV import for official exchange instrument-master files.

## API
- `GET /api/instruments?q=&exchange=&sector=&page=1&page_size=50`
- `GET /api/instruments/sectors`
- `GET /api/instruments/{instrument_id}`
- `POST /api/instruments/import-csv` (multipart CSV; authenticated)

CSV required headers: `symbol,exchange`; optional: `name,isin,sector,industry,listing_status,security_type`. Exchange values must be NSE or BSE. Existing instrument rows are updated by `(symbol, exchange)`; missing rows are not deleted. Max upload size is 8 MB.

## Important data limitation
The application does not claim that a complete NSE/BSE directory is preloaded. Populate it using the latest official exchange instrument-master CSV. This keeps discovery independent of Yahoo Finance and avoids fabricating symbols. Price data remains separately synchronized through the configured provider.

## Deployment
The backend start command already runs `alembic upgrade head`; migration `0002_instrument_master` adds nullable descriptive fields and indexes to the existing `stocks` table. Back up the database before production migrations.

A small CSV template is provided at `docs/instrument-master-template.csv` for validating the import workflow only; it is not a complete exchange listing. Replace/extend it with current official exchange files before production use.
