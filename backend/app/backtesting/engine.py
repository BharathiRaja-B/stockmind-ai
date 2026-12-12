"""Event-driven, long-only historical backtesting with next-bar execution.

Signals are computed from completed bars and orders execute no earlier than the
following bar's open. This intentionally avoids same-bar look-ahead execution.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
import pandas as pd

StrategyName = Literal["sma_crossover", "buy_and_hold"]


@dataclass
class BacktestConfig:
    initial_capital: float = 100_000.0
    transaction_cost_bps: float = 10.0
    slippage_bps: float = 5.0
    position_fraction: float = 1.0
    strategy: StrategyName = "sma_crossover"
    fast_window: int = 20
    slow_window: int = 50


def _validate_bars(frame: pd.DataFrame) -> pd.DataFrame:
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    data = frame.copy()
    data["timestamp"] = pd.to_datetime(data["timestamp"], utc=True, errors="coerce")
    for col in ("open", "high", "low", "close", "volume"):
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data = data.dropna(subset=list(required)).sort_values("timestamp")
    data = data.drop_duplicates("timestamp", keep="last").reset_index(drop=True)
    if len(data) < 3:
        raise ValueError("At least three valid OHLCV bars are required.")
    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("OHLC prices must be positive.")
    if (data["volume"] < 0).any():
        raise ValueError("Volume cannot be negative.")
    if (data["high"] < data[["open", "close", "low"]].max(axis=1)).any():
        raise ValueError("Invalid OHLC data: high is below another price.")
    if (data["low"] > data[["open", "close", "high"]].min(axis=1)).any():
        raise ValueError("Invalid OHLC data: low is above another price.")
    return data


def _signals(data: pd.DataFrame, config: BacktestConfig) -> pd.Series:
    if config.strategy == "buy_and_hold":
        result = pd.Series(0, index=data.index, dtype=int)
        result.iloc[0] = 1
        return result
    if config.strategy != "sma_crossover":
        raise ValueError("Unsupported strategy. Use sma_crossover or buy_and_hold.")
    if config.fast_window < 2 or config.slow_window <= config.fast_window:
        raise ValueError("Require 2 <= fast_window < slow_window.")
    fast = data.close.rolling(config.fast_window, min_periods=config.fast_window).mean()
    slow = data.close.rolling(config.slow_window, min_periods=config.slow_window).mean()
    # Desired position after each bar closes. Execution occurs at next bar open.
    return (fast > slow).astype(int)


def run_backtest(frame: pd.DataFrame, config: BacktestConfig) -> dict:
    if config.initial_capital <= 0:
        raise ValueError("initial_capital must be positive.")
    if not 0 <= config.position_fraction <= 1:
        raise ValueError("position_fraction must be between 0 and 1.")
    if config.transaction_cost_bps < 0 or config.slippage_bps < 0:
        raise ValueError("Costs and slippage cannot be negative.")

    data = _validate_bars(frame)
    desired = _signals(data, config)
    cost_rate = (config.transaction_cost_bps + config.slippage_bps) / 10_000.0
    cash = float(config.initial_capital)
    shares = 0.0
    trades: list[dict] = []
    equity_points: list[dict] = []
    entry = None
    previous_position = 0

    for i, row in data.iterrows():
        # Position target formed at the prior close; execute at this bar's open.
        target = int(desired.iloc[i - 1]) if i > 0 else 0
        execution_price = float(row.open)
        if target != previous_position:
            if target == 1 and shares == 0:
                budget = cash * config.position_fraction
                buy_price = execution_price * (1 + cost_rate)
                quantity = budget / buy_price
                if quantity > 0:
                    cash -= quantity * buy_price
                    shares = quantity
                    entry = {"timestamp": row.timestamp.isoformat(), "price": buy_price, "quantity": quantity}
            elif target == 0 and shares > 0:
                sell_price = execution_price * (1 - cost_rate)
                proceeds = shares * sell_price
                cash += proceeds
                pnl = proceeds - shares * float(entry["price"])
                trades.append({"entry_time": entry["timestamp"], "exit_time": row.timestamp.isoformat(),
                               "entry_price": entry["price"], "exit_price": sell_price,
                               "quantity": shares, "pnl": pnl, "return_pct": (sell_price / entry["price"] - 1) * 100})
                shares = 0.0
                entry = None
        previous_position = target
        equity = cash + shares * float(row.close)
        equity_points.append({"timestamp": row.timestamp.isoformat(), "equity": equity})

    # Close any open position at the final close, including estimated costs.
    if shares > 0:
        last = data.iloc[-1]
        sell_price = float(last.close) * (1 - cost_rate)
        proceeds = shares * sell_price
        cash += proceeds
        pnl = proceeds - shares * float(entry["price"])
        trades.append({"entry_time": entry["timestamp"], "exit_time": last.timestamp.isoformat(),
                       "entry_price": entry["price"], "exit_price": sell_price,
                       "quantity": shares, "pnl": pnl, "return_pct": (sell_price / entry["price"] - 1) * 100})
        shares = 0.0
        equity_points[-1]["equity"] = cash

    equity = pd.Series([p["equity"] for p in equity_points], dtype=float)
    returns = equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    total_return = (cash / config.initial_capital - 1) * 100
    running_peak = equity.cummax()
    drawdowns = equity / running_peak - 1
    max_drawdown = float(drawdowns.min() * 100)
    periods_per_year = 252  # Daily bars; intraday intervals are not annualized here.
    sharpe = 0.0
    sortino = 0.0
    if len(returns) > 1 and returns.std(ddof=1) > 0:
        sharpe = float(np.sqrt(periods_per_year) * returns.mean() / returns.std(ddof=1))
    downside = returns[returns < 0]
    if len(downside) > 1 and downside.std(ddof=1) > 0:
        sortino = float(np.sqrt(periods_per_year) * returns.mean() / downside.std(ddof=1))
    wins = sum(t["pnl"] > 0 for t in trades)
    gross_profit = sum(max(t["pnl"], 0) for t in trades)
    gross_loss = abs(sum(min(t["pnl"], 0) for t in trades))
    metrics = {
        "initial_capital": config.initial_capital, "final_equity": cash,
        "total_pnl": cash - config.initial_capital, "total_return_pct": total_return,
        "trade_count": len(trades), "winning_trades": wins,
        "losing_trades": len(trades) - wins,
        "win_rate_pct": (wins / len(trades) * 100) if trades else 0.0,
        "max_drawdown_pct": max_drawdown, "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "profit_factor": (gross_profit / gross_loss) if gross_loss > 0 else (None if gross_profit > 0 else 0.0),
        "transaction_cost_bps": config.transaction_cost_bps,
        "slippage_bps": config.slippage_bps,
        "execution_assumption": "Signals use completed close; orders execute at next bar open; final position liquidated at final close.",
    }
    return {"metrics": metrics, "trades": trades, "equity_curve": equity_points,
            "config": asdict(config), "bars_used": len(data),
            "start": data.timestamp.iloc[0].isoformat(), "end": data.timestamp.iloc[-1].isoformat()}
