# Phase 13 — Authentication, Authorization and Deployment Hardening

## Implemented

- User registration and login endpoints.
- Argon2id password hashing; raw passwords are never stored.
- HS256 JWT access tokens with issuer, type, issued-at and expiry claims.
- Bearer authentication on all market, model, news, signal and backtest routes.
- Portfolio queries and mutations are scoped to the authenticated owner. Cross-user access returns 404 to avoid disclosing resource existence.
- Assistant conversations are scoped to the authenticated user; portfolio context retrieval filters by owner.
- Alembic migration bootstraps a clean schema and adds nullable `owner_id` fields to Phase 1–12 installations while preserving their data.
- Liveness and database readiness endpoints.
- Docker Compose startup migration, DB/API health checks, React production build + Nginx frontend service, and required secret variables.
- Production configuration rejects the known development JWT secret and wildcard CORS.
- React login/register gate; API calls attach the bearer token; sign-out clears local browser state.

## API

- `POST /api/auth/register` — create account and receive access token.
- `POST /api/auth/login` — authenticate and receive access token.
- `GET /api/auth/me` — current account.
- `GET /api/health` — liveness.
- `GET /api/ready` — database readiness.

All other application routes require `Authorization: Bearer <token>`.

## Existing database behavior

The migration adds nullable ownership columns. Existing portfolios and assistant conversations are left unclaimed (`owner_id IS NULL`) and cannot be read by new accounts. This prevents accidental disclosure or arbitrary reassignment. A deliberate owner-claim/import workflow is a future feature; do not manually set ownership without verifying identity and audit requirements.

## Verification boundaries

Unit tests cover password hashing, token validation, account registration/login, unauthenticated route rejection, cross-user portfolio isolation, assistant conversation ownership and database readiness. Frontend TSX syntax transpilation passes. Docker/PostgreSQL startup and the Nginx frontend image build must be run in the target environment; npm registry DNS was unavailable in this build environment. External provider calls are not part of deterministic unit tests.

## Remaining production work

- HTTPS termination and secure cookie/BFF architecture.
- Rate limiting and abuse controls for registration/login and compute-heavy endpoints.
- Email verification, password reset, refresh-token rotation and token revocation.
- Audit logging, alerting, backups and tested restore procedure.
- Secret rotation and deployment-specific CORS/host allowlists.
- Full browser E2E and load/security testing.
