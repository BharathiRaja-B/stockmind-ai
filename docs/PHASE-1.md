# Phase 1 — Architecture and project setup

## Delivered
- Monorepo layout separating frontend, backend, tests, and documentation.
- FastAPI application with versioned API prefix and health endpoint.
- Environment-based configuration through Pydantic Settings.
- React + TypeScript + Vite frontend foundation with dark dashboard shell.
- PostgreSQL development service and API Dockerfile.
- Initial automated API tests.

## Deliberate non-goals
No market provider, database schema, model, indicator, signal, or financial output is implemented in Phase 1. This prevents a visual shell from being mistaken for a functioning financial system.

## Exit criteria
- Backend imports and starts.
- `/api/health` returns HTTP 200.
- API tests pass.
- Frontend dependencies install and Vite builds successfully.
