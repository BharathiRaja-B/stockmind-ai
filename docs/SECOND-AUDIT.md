# Second Independent Audit — Phase 14 Release Candidate

## Scope

The Phase 14 archive was extracted and inspected again. The backend test suite was rerun after code-level review. This pass focused on market-data synchronization semantics, chronological portfolio accounting, API authorization boundaries, migration configuration, and deployment reproducibility.

## Verification performed

- ZIP integrity: passed.
- Backend automated tests: **66 passed, 0 failed**.
- Python bytecode compilation (`compileall`): passed.
- Docker Compose YAML parsing: passed; expected services are `db`, `api`, and `frontend`.
- The acceptance suite exercises authenticated API-to-database flows using a disposable SQLite database and deterministic test-only OHLCV fixtures.
- Migration tests in the backend suite cover fresh schema creation and the simulated legacy upgrade path.

## Additional defects found and fixed

### 1. Existing market bars were never refreshed

Previously, synchronization skipped every timestamp already present in the database. This meant revised provider observations and the current incomplete daily candle could remain stale indefinitely.

The synchronization service now:

- Inserts new timestamps.
- Updates existing OHLCV values and provider/freshness metadata when a provider revises a bar.
- Refreshes `retrieved_at` when an existing observation is fetched again.
- Counts unchanged observations separately.

A regression test verifies that a revised bar updates its close and volume while an unchanged bar is skipped.

### 2. Backdated portfolio transactions could create an invalid historical ledger

Previously, SELL validation checked only the current remaining quantity. A backdated SELL could pass that check even if the portfolio did not own the shares on the transaction date, causing later ledger reconstruction to fail.

The API now validates the complete proposed transaction history in chronological order before committing. A regression assertion verifies that a backdated sale preceding the purchase is rejected with HTTP 422.

## Remaining release blockers / unverified checks

These checks were not executable in this environment and must not be represented as passing:

- Docker Engine and Docker Compose image build/startup (Docker CLI unavailable).
- Live PostgreSQL 16 service connectivity and migration against that service (no PostgreSQL service/driver available in this runtime).
- Full frontend TypeScript production build (`npm install` timed out; no `package-lock.json` is present, so reproducible `npm ci` is not yet possible).
- Live Yahoo Finance and GDELT provider connectivity.
- Real external LLM endpoint verification.
- Browser-based end-to-end tests against the Docker-served frontend.

## Security and operational work still recommended before public deployment

- Login and registration rate limiting / abuse protection.
- Email verification and account recovery.
- Refresh-token rotation and revocation.
- Prefer HttpOnly secure cookies with an appropriate BFF/session design over persistent localStorage bearer tokens for a public web deployment.
- HTTPS termination, production CORS allowlisting, secret management, database backups, monitoring, and alerting.

## Conclusion

The code-level re-audit found and fixed two correctness defects. The backend suite and static configuration checks pass. This release candidate is **not yet certified production-ready** because Docker, PostgreSQL service integration, frontend production compilation, and live external integrations remain unverified.
