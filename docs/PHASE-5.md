# Phase 5 — Automated Training and Evaluation

## Implemented

- Purged expanding-window walk-forward evaluation for tabular estimators.
- The purge gap equals the forward-return horizon, preventing training labels from overlapping the next validation block.
- Per-fold and pooled out-of-sample MAE, RMSE, R², zero-return baseline MAE, directional accuracy, and MAE improvement.
- Conservative candidate eligibility gate: pooled MAE must beat the zero-return benchmark, directional accuracy must exceed 50%, and optional minimum MAE improvement must be met.
- Candidate artifacts are fitted on all available labeled rows only after passing the evaluation gate.
- Persistent `model_training_history` records with symbol, exchange, horizon, fold metrics, eligibility, rejection reasons, duration, and artifact version.
- API endpoints `POST /api/models/evaluate` and `GET /api/models/history`.

## Evaluate a candidate

```bash
curl -X POST 'http://localhost:8000/api/models/evaluate' \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","horizon":5,"model_name":"random_forest","n_splits":5,"min_improvement":0.02}'
```

The `min_improvement` value is the minimum fractional MAE improvement over the zero-return baseline. Use `0` to require only the baseline and directional gates.

## Review training history

```bash
curl 'http://localhost:8000/api/models/history?symbol=RELIANCE&horizon=5&limit=50'
```

## Important limitations

- The evaluator currently supports tabular estimators: Linear/Ridge, Random Forest, Gradient Boosting, Extra Trees, SVR, XGBoost, and LightGBM. ARIMA, LSTM, and GRU are intentionally excluded from this endpoint until dedicated sequence-aware walk-forward adapters are implemented; forcing them through a tabular interface would misalign predictions or evaluate the wrong target.
- The zero-return benchmark is a simple forecasting baseline, not a buy-and-hold or trading-strategy benchmark.
- Eligibility is not a probability of profit, not proof of economic value after costs, and not an automatic production deployment. A later phase must add strategy backtests, costs, slippage, risk limits, and ongoing monitoring before any production decision.
- Training history uses SQLAlchemy `create_all` for this MVP. Production deployments should use Alembic migrations.
- This phase does not yet schedule periodic retraining; it records auditable evaluations and supports manual retraining through API calls.
