# Phase 4 — Machine Learning Engine

## Implemented

- Leakage-aware supervised dataset builder: features at timestamp `t` predict close-to-close return at `t+h`.
- Tabular regressors: Linear Regression, Ridge, Random Forest, Gradient Boosting, Extra Trees, SVR.
- Optional model adapters: XGBoost, LightGBM, ARIMA, LSTM and GRU.
- Chronological holdout split (no shuffle), regression metrics (MAE, RMSE, MAPE where defined, R²), and versioned joblib artifacts with JSON metadata.
- Weighted prediction ensemble and stacking-regressor factory.
- FastAPI model discovery and single-model training endpoint.

## Install

Base tabular models:

```bash
cd backend
pip install -e ".[dev]"
```

Optional model families:

```bash
pip install -e ".[boosting]"       # XGBoost + LightGBM
pip install -e ".[time-series]"    # ARIMA via statsmodels
pip install -e ".[deep-learning]"  # LSTM + GRU via PyTorch
pip install -e ".[all-ml]"         # all optional model dependencies
```

## API

```bash
curl http://localhost:8000/api/models
curl -X POST http://localhost:8000/api/models/train \
  -H 'Content-Type: application/json' \
  -d '{"symbol":"RELIANCE","exchange":"NSE","interval":"1d","horizon":5,"model_name":"random_forest"}'
```

The training endpoint requires a stock already synchronized into PostgreSQL and at least 260 OHLCV observations. Artifacts are written to `backend/artifacts/`. The response reports a single chronological holdout result.

## Important limitations

- This phase provides model building blocks and a basic training primitive, not production model promotion.
- A single chronological holdout is not adequate evidence for deployment. Phase 5 adds walk-forward/expanding-window evaluation, benchmark comparisons, eligibility gates, and training history.
- ARIMA is a univariate baseline over the training target-return series; it is not directly comparable to multivariate models without careful protocol alignment.
- LSTM/GRU are optional and computationally expensive; defaults are deliberately small for development. Sequence predictions require enough context.
- Stacking uses sklearn's time-series-inappropriate default internal CV unless configured otherwise. Do not use it for production evaluation as-is; Phase 5 must replace it with a time-aware out-of-fold design.
- The API does not claim that model availability means a model is trained, validated, profitable, or approved for production.
- Prediction intervals and calibrated uncertainty are not implemented until Phase 6.
