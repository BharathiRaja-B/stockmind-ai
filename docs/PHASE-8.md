# Phase 8 — Historical Backtesting Engine

## Implemented

- Daily-bar backtests for `sma_crossover` and `buy_and_hold`.
- Configurable initial capital, transaction costs (basis points), slippage (basis points), and capital fraction per position.
- Configurable fast/slow moving-average windows.
- Long-only, single-position execution model; no leverage or short selling.
- Trade ledger, equity curve, P&L, win rate, profit factor, maximum drawdown, Sharpe and Sortino ratios.
- Persistent run metadata and summary metrics in `backtest_results`.
- API to execute and retrieve historical runs.

## Execution and bias controls

A signal is calculated from a completed bar's close. A change in target position is executed no earlier than the next bar's open. Entry/exit costs and slippage are applied adversely. Any open position is liquidated at the final bar's close, with costs. This prevents same-bar close look-ahead in the included strategies.

The SMA strategy uses only rolling historical closes. The buy-and-hold strategy enters at the next available bar open. The engine sorts timestamps, removes duplicate timestamps, validates OHLC consistency, and rejects invalid prices/volume.

## API

`POST /api/backtest`

Example:

```json
{
  "symbol": "RELIANCE",
  "exchange": "NSE",
  "interval": "1d",
  "start": "2024-01-01T00:00:00Z",
  "end": "2025-12-31T23:59:59Z",
  "strategy": "sma_crossover",
  "initial_capital": 100000,
  "transaction_cost_bps": 10,
  "slippage_bps": 5,
  "position_fraction": 1.0,
  "fast_window": 20,
  "slow_window": 50
}
```

`GET /api/backtest/history?symbol=RELIANCE&limit=20`

Only daily bars are accepted in this phase because the annualization convention is 252 sessions. Intraday backtesting requires exchange-session-aware annualization and is intentionally rejected.

## Metrics

- Total P&L and return use final liquidated equity.
- Maximum drawdown is calculated from the daily marked-to-market equity curve.
- Sharpe uses daily equity returns and a zero risk-free rate.
- Sortino uses negative daily returns as downside deviation and a zero MAR.
- Profit factor is gross winning trade P&L divided by absolute gross losing trade P&L.
- Win rate counts closed trades with positive net P&L after modeled costs.

## Known limitations — do not interpret results as production-grade evidence

- Strategies are long-only and use one position at a time. No shorting, leverage, partial fills, market impact, liquidity constraints, taxes, brokerage minimums, or exchange-specific fees are modeled.
- Execution is approximated at the next bar open; gaps and intrabar stop/target ordering are not modeled because Phase 8 does not yet use stop/target orders.
- Corporate-action adjustment and dividend treatment depend on the source OHLCV provider and must be verified before interpreting long-period returns.
- The engine does not yet correct survivorship bias or guarantee point-in-time universe membership.
- No benchmark-relative alpha, beta, or benchmark buy-and-hold comparison is included yet.
- Sharpe/Sortino assume daily observations and 252 sessions; risk-free rate is zero.
- Historical backtests are not forecasts and do not imply future profitability.

No live orders are sent.
