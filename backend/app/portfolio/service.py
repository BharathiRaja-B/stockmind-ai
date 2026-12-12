from collections import defaultdict
from datetime import datetime, timezone
from math import sqrt

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.market import MarketBar, Stock
from app.models.portfolio import Portfolio, PortfolioTransaction, WatchlistItem
from app.models.prediction import StockPrediction
from app.models.signal import TradingSignal

TRADING_DAYS = 252


def _transactions(db: Session, portfolio_id: int) -> list[PortfolioTransaction]:
    return db.scalars(
        select(PortfolioTransaction)
        .where(PortfolioTransaction.portfolio_id == portfolio_id)
        .order_by(PortfolioTransaction.executed_at, PortfolioTransaction.id)
    ).all()


def position_ledger(rows: list[PortfolioTransaction]) -> dict[int, dict]:
    """Rebuild long-only positions using weighted-average cost, including buy fees."""
    state: dict[int, dict] = defaultdict(lambda: {
        "quantity": 0.0, "cost_basis": 0.0, "realized_pnl": 0.0,
        "bought_quantity": 0.0, "sold_quantity": 0.0,
    })
    for tx in rows:
        item = state[tx.stock_id]
        quantity, price, fees = float(tx.quantity), float(tx.price), float(tx.fees)
        if tx.side == "BUY":
            item["quantity"] += quantity
            item["cost_basis"] += quantity * price + fees
            item["bought_quantity"] += quantity
        elif tx.side == "SELL":
            if quantity > item["quantity"] + 1e-9:
                raise ValueError(f"Transaction history oversells stock_id={tx.stock_id}")
            average_cost = item["cost_basis"] / item["quantity"] if item["quantity"] else 0.0
            item["realized_pnl"] += quantity * price - fees - quantity * average_cost
            item["cost_basis"] -= quantity * average_cost
            item["quantity"] -= quantity
            item["sold_quantity"] += quantity
    for item in state.values():
        if abs(item["quantity"]) < 1e-9:
            item["quantity"] = 0.0
            item["cost_basis"] = 0.0
        item["average_cost"] = item["cost_basis"] / item["quantity"] if item["quantity"] else 0.0
    return dict(state)


def latest_marks(db: Session, stock_ids: list[int], interval: str = "1d") -> dict[int, dict]:
    marks: dict[int, dict] = {}
    for stock_id in stock_ids:
        bar = db.scalar(
            select(MarketBar)
            .where(MarketBar.stock_id == stock_id, MarketBar.interval == interval)
            .order_by(MarketBar.timestamp.desc()).limit(1)
        )
        if bar:
            marks[stock_id] = {
                "price": float(bar.close), "timestamp": bar.timestamp,
                "data_status": bar.data_status, "provider": bar.provider,
            }
    return marks


def portfolio_summary(db: Session, portfolio: Portfolio) -> dict:
    transactions = _transactions(db, portfolio.id)
    ledger = position_ledger(transactions)
    stock_ids = list(ledger)
    stocks = {s.id: s for s in db.scalars(select(Stock).where(Stock.id.in_(stock_ids))).all()} if stock_ids else {}
    marks = latest_marks(db, [sid for sid, pos in ledger.items() if pos["quantity"] > 0])
    holdings = []
    invested = 0.0
    market_value = 0.0
    unrealized = 0.0
    realized = 0.0
    net_contributions = 0.0
    included_value = 0.0
    excluded_currencies: set[str] = set()
    weights: dict[int, float] = {}
    for tx in transactions:
        tx_stock = tx.stock
        if tx_stock and tx_stock.currency.upper() == portfolio.base_currency.upper():
            gross = float(tx.quantity) * float(tx.price)
            net_contributions += gross + float(tx.fees) if tx.side == "BUY" else -(gross - float(tx.fees))
    for stock_id, position in ledger.items():
        quantity = position["quantity"]
        stock = stocks.get(stock_id)
        if stock is None:
            continue
        currency_match = stock.currency.upper() == portfolio.base_currency.upper()
        if currency_match:
            realized += position["realized_pnl"]
        if quantity <= 0:
            continue
        mark = marks.get(stock_id)
        current_value = mark["price"] * quantity if mark else None
        cost = position["cost_basis"]
        pnl = current_value - cost if current_value is not None else None
        if currency_match:
            invested += cost
            if current_value is not None:
                market_value += current_value
                unrealized += pnl or 0.0
                included_value += current_value
                weights[stock_id] = current_value
        else:
            excluded_currencies.add(stock.currency.upper())
        holdings.append({
            "stock_id": stock_id, "symbol": stock.symbol, "name": stock.name,
            "exchange": stock.exchange, "currency": stock.currency,
            "quantity": quantity, "average_cost": position["average_cost"],
            "cost_basis": cost, "current_price": mark["price"] if mark else None,
            "current_price_at": mark["timestamp"].isoformat() if mark else None,
            "current_value": current_value, "unrealized_pnl": pnl,
            "realized_pnl": position["realized_pnl"],
            "return_pct": (pnl / cost * 100) if pnl is not None and cost else None,
            "data_status": mark["data_status"] if mark else None,
            "provider": mark["provider"] if mark else None,
            "included_in_base_currency_totals": currency_match,
        })
    for item in holdings:
        item["allocation_pct"] = (
            item["current_value"] / included_value * 100
            if item["included_in_base_currency_totals"] and item["current_value"] is not None and included_value
            else None
        )
    return {
        "portfolio": {"id": portfolio.id, "name": portfolio.name, "base_currency": portfolio.base_currency,
                      "created_at": portfolio.created_at.isoformat()},
        "summary": {
            "total_invested": invested, "current_market_value": market_value,
            "unrealized_pnl": unrealized, "realized_pnl": realized,
            "total_pnl": unrealized + realized,
            "net_capital_contributed": net_contributions,
            "total_return_pct": ((unrealized + realized) / net_contributions * 100) if net_contributions > 0 else None,
            "priced_holdings": sum(1 for h in holdings if h["current_price"] is not None),
            "unpriced_holdings": sum(1 for h in holdings if h["current_price"] is None),
            "excluded_currencies": sorted(excluded_currencies),
        },
        "holdings": holdings,
        "methodology": "Long-only positions; weighted-average cost including buy fees; sell fees reduce proceeds. Latest stored daily close is used as a mark, not a live quote. FX conversion is not performed.",
    }


def portfolio_risk(db: Session, portfolio: Portfolio, lookback: int = 252) -> dict:
    summary = portfolio_summary(db, portfolio)
    holdings = [h for h in summary["holdings"] if h["current_value"] is not None and h["included_in_base_currency_totals"]]
    total = sum(h["current_value"] for h in holdings)
    if not holdings or total <= 0:
        return {"available": False, "reason": "No priced holdings in the portfolio base currency.", "lookback": lookback}
    series: dict[str, object] = {}
    weights: dict[str, float] = {}
    for holding in holdings:
        bars = db.scalars(
            select(MarketBar).where(MarketBar.stock_id == holding["stock_id"], MarketBar.interval == "1d")
            .order_by(MarketBar.timestamp.desc()).limit(lookback + 1)
        ).all()
        bars.reverse()
        if len(bars) >= 3:
            dates = [bar.timestamp.date().isoformat() for bar in bars]
            closes = np.asarray([float(bar.close) for bar in bars], dtype=float)
            returns = np.diff(closes) / closes[:-1]
            series[holding["symbol"]] = dict(zip(dates[1:], returns.tolist()))
            weights[holding["symbol"]] = holding["current_value"] / total
    missing_history = [h["symbol"] for h in holdings if h["symbol"] not in series]
    if missing_history:
        return {"available": False, "reason": "Insufficient daily history for every priced holding: " + ", ".join(missing_history), "lookback": lookback}
    if not series:
        return {"available": False, "reason": "Insufficient daily price history to estimate risk.", "lookback": lookback}
    import pandas as pd
    returns_frame = pd.DataFrame(series).sort_index().tail(lookback).dropna(how="any")
    if len(returns_frame) < 20:
        return {"available": False, "reason": "At least 20 aligned daily return observations are required.", "observations": len(returns_frame), "lookback": lookback}
    weight_vector = np.asarray([weights[col] for col in returns_frame.columns], dtype=float)
    portfolio_returns = returns_frame.to_numpy() @ weight_vector
    volatility = float(np.std(portfolio_returns, ddof=1) * sqrt(TRADING_DAYS))
    mean_daily = float(np.mean(portfolio_returns))
    downside_deviation = float(np.sqrt(np.mean(np.minimum(portfolio_returns, 0.0) ** 2)))
    sharpe = (mean_daily * TRADING_DAYS) / (float(np.std(portfolio_returns, ddof=1)) * sqrt(TRADING_DAYS)) if np.std(portfolio_returns, ddof=1) > 0 else None
    sortino = (mean_daily * TRADING_DAYS) / (downside_deviation * sqrt(TRADING_DAYS)) if downside_deviation > 0 else None
    equity = np.cumprod(1 + portfolio_returns)
    peaks = np.maximum.accumulate(equity)
    drawdown = equity / peaks - 1
    corr = returns_frame.corr().round(4).fillna(0).to_dict()
    return {
        "available": True, "observations": len(returns_frame), "lookback": lookback,
        "annualized_volatility_pct": volatility * 100,
        "annualized_sharpe_ratio": float(sharpe) if sharpe is not None else None,
        "annualized_sortino_ratio": float(sortino) if sortino is not None else None,
        "historical_max_drawdown_pct": float(np.min(drawdown) * 100),
        "correlation_matrix": corr,
        "weights": {col: weights[col] for col in returns_frame.columns},
        "methodology": "Daily close-to-close returns; current market-value weights held constant over the lookback; annualization assumes 252 trading sessions. Estimates are historical, not forward risk forecasts.",
    }


def list_watchlist(db: Session, portfolio_id: int) -> list[dict]:
    rows = db.scalars(select(WatchlistItem).where(WatchlistItem.portfolio_id == portfolio_id).order_by(WatchlistItem.added_at.desc())).all()
    marks = latest_marks(db, [row.stock_id for row in rows])
    output = []
    for row in rows:
        stock = row.stock
        mark = marks.get(row.stock_id)
        prediction = db.scalar(select(StockPrediction).where(StockPrediction.stock_id == row.stock_id)
                               .order_by(StockPrediction.created_at.desc()).limit(1))
        signal = db.scalar(select(TradingSignal).where(TradingSignal.stock_id == row.stock_id)
                           .order_by(TradingSignal.created_at.desc()).limit(1))
        output.append({"id": row.id, "symbol": stock.symbol, "name": stock.name, "exchange": stock.exchange,
                       "currency": stock.currency, "latest_close": mark["price"] if mark else None,
                       "price_timestamp": mark["timestamp"].isoformat() if mark else None,
                       "data_status": mark["data_status"] if mark else None,
                       "latest_prediction": ({"direction": prediction.direction,
                           "predicted_return_pct": prediction.predicted_return * 100,
                           "horizon": prediction.horizon, "created_at": prediction.created_at.isoformat()}
                           if prediction else None),
                       "latest_signal": ({"classification": signal.classification,
                           "created_at": signal.created_at.isoformat()} if signal else None),
                       "notes": row.notes, "added_at": row.added_at.isoformat()})
    return output
