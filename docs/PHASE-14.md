# Phase 14 — Integration Acceptance & Release Hardening

## Why this phase exists

A passing unit-test suite does not prove that the application works across its API, database, authentication, portfolio ledger, and research routes. Phase 14 adds deterministic end-to-end API acceptance coverage and a deployment preflight utility. The tests use a test-only synthetic OHLCV fixture; no fixture data is shipped into application runtime or represented as actual market data.

## Phase 13 audit

The Phase 13 archive was re-opened and checked rather than relying on its previous status summary.

Verified in this environment:

- Existing backend suite: 60 tests passed.
- Fresh Alembic migration against SQLite: passed.
- Upgrade of a simulated Phase 12 schema to Phase 13: passed; a seeded legacy portfolio and assistant message were preserved, and both new `owner_id` columns were `NULL` as designed.
- Python compilation: passed.
- Docker Engine/Compose: unavailable in this execution environment.
- Frontend production build: not verified; `npm install` did not complete before the environment execution timeout, and no `package-lock.json` is present.
- Live Yahoo Finance, GDELT, OpenAI-compatible LLM, and PostgreSQL service connectivity: not verified.

### Issue found and fixed

The checked-in `.env.example` listed only `http://localhost:5173` as a CORS origin, while the Docker Compose frontend is served from `http://localhost:8080`. Browsers would block the Docker-served frontend from calling the API with that sample configuration. The example now includes both local origins. Production CORS validation also rejects a wildcard entry even when it is mixed into a comma-separated allowlist.

## Phase 14 implementation

### End-to-end acceptance tests

`backend/tests/test_acceptance_e2e.py` exercises the integrated FastAPI application with a disposable SQLite database and a deterministic 260-observation test fixture:

1. Register and authenticate a user.
2. Read the stored instrument directory.
3. Retrieve historical OHLCV and verify provider/freshness metadata.
4. Calculate and retrieve technical indicators.
5. Create a user-owned portfolio.
6. Record a BUY transaction and retrieve the resulting holding.
7. Execute and persist a daily SMA-crossover backtest.
8. Retrieve the news collection (empty is a valid response; no news is fabricated).
9. Verify user isolation and authentication requirements.
10. Verify public health/readiness endpoints.

These tests validate API-to-database integration. They do not claim that external market providers or actual market data were tested.

### Deployment preflight

Run from `backend/` after configuring `.env` and applying migrations:

```bash
python scripts/preflight.py
# With Docker Compose: docker compose exec api python scripts/preflight.py
```

The script checks required configuration, JWT secret length, CORS configuration, optional LLM credentials, database connectivity, and whether the database Alembic revision matches the migration head. It reports exception types only and does not print database credentials or API keys.

## Verification

- Backend tests: **66 passed, 0 failed**.
- Python `compileall`: passed.
- Fresh migration: passed.
- Simulated Phase 12 → Phase 13 migration: passed.
- Deployment preflight against a migrated SQLite acceptance database: **5/5 checks passed**.
- Docker Compose YAML parsing: passed.
- Frontend TSX syntax transpilation: passed (syntax only; not a full TypeScript type-check or production bundle).

## Remaining release gates

Do not label this release production-ready until these environment-dependent checks pass:

- Build and start all Docker images with `docker compose up --build`.
- Run migrations and health checks against PostgreSQL 16, not only SQLite.
- Run a full frontend `npm ci && npm run build` after committing a generated `package-lock.json`.
- Verify Yahoo Finance/GDELT connectivity and provider failure handling.
- Verify the configured LLM endpoint with a real test key, if LLM mode is enabled.
- Exercise browser workflows against the deployed frontend/API and test HTTPS/CORS settings.

Security hardening still recommended before public multi-user exposure: login/register rate limiting, email verification and recovery, refresh-token rotation/revocation, secure HttpOnly-cookie/BFF sessions instead of localStorage bearer tokens, HTTPS termination, secrets management, and operational monitoring.
