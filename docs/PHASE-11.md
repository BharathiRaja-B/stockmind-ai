# Phase 11 — AI Stock Market Assistant

## Delivered

- Provider-independent LLM interface and OpenAI-compatible chat-completions adapter.
- Supports configured OpenAI-compatible hosted gateways and local endpoints.
- Explicit offline grounded mode when no LLM is configured; no fake LLM claims.
- Retrieval from stored OHLCV, technical indicators, forecasts, research signals, model evaluation,
  news headlines/sentiment and backtest records.
- Exact symbol resolution from user selection or known stored ticker/company-name matches.
- One- or two-instrument context for company comparisons.
- Beginner and analyst response modes.
- Persisted conversations and message history.
- Source IDs and publisher links returned alongside responses.
- Stale forecast/signal detection against the latest stored daily bar.
- System instructions distinguish observed facts, model forecasts, research signals and headlines;
  retrieved news text is treated as untrusted input.
- API key is never returned by status or chat endpoints.
- React assistant page with stock selection, optional comparison, explanation mode, conversation
  history in browser storage, retrieval trace and provider status.

## API

- `GET /api/assistant/status`
- `POST /api/assistant/chat`
- `GET /api/assistant/conversations/{conversation_id}`

## Configuration

See `.env.example` for `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` and timeout.
`LLM_PROVIDER=none` is the default. Set `LLM_PROVIDER=openai_compatible` to enable a configured
OpenAI-compatible endpoint. Hosted providers may charge for usage; a compatible local endpoint can
be used where available.

## Validation

- Backend test suite: 43 passed.
- Python compile check: passed.
- FastAPI route registration/OpenAPI generation: passed.
- Frontend source and styles updated. A fresh npm install/build was not completed in this execution
environment because dependency installation timed out; run `npm ci` (or `npm install`) and
`npm run build` locally before deployment.
- Live external LLM calls and PostgreSQL production integration remain environment-dependent and
  must be verified with the user's configured credentials/database.

## Known limitations

- The first adapter targets OpenAI-compatible chat-completions APIs; native provider-specific SDKs
  are not separately implemented.
- Retrieval currently uses the selected exchange and daily bars for the market snapshot.
- News retrieval uses stored headlines, not full article text.
- Conversations are local application records; authentication/tenant isolation is not yet implemented.
- The assistant is an educational/research interface, not a financial adviser or trading system.
