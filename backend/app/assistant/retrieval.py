"""Retrieve verified market, indicator, forecast, signal, news and backtest records."""
from __future__ import annotations

from datetime import timezone

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.features.indicators import calculate_indicators
from app.models.backtest import BacktestResult
from app.models.market import MarketBar, Stock
from app.models.news import NewsArticle
from app.models.prediction import StockPrediction
from app.models.signal import TradingSignal
from app.models.training import ModelTrainingHistory
from app.models.portfolio import Portfolio
from app.portfolio.service import portfolio_summary, portfolio_risk


def _iso(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.isoformat()


def _number(value):
    if value is None or pd.isna(value):
        return None
    return round(float(value), 6)


def retrieve_instrument_context(db: Session, symbol: str, exchange: str) -> tuple[dict, list[dict]]:
    stock = db.scalar(select(Stock).where(Stock.symbol == symbol.upper(), Stock.exchange == exchange.upper()))
    if stock is None:
        return {"symbol": symbol.upper(), "exchange": exchange.upper(), "available": False}, []

    context: dict = {"symbol": stock.symbol, "company_name": stock.name, "exchange": stock.exchange,
                     "currency": stock.currency, "available": True}
    sources: list[dict] = []
    bars = db.scalars(select(MarketBar).where(MarketBar.stock_id == stock.id, MarketBar.interval == "1d")
                      .order_by(desc(MarketBar.timestamp)).limit(260)).all()
    bars.reverse()
    if bars:
        latest = bars[-1]
        previous = bars[-2] if len(bars) > 1 else None
        change = float(latest.close) - float(previous.close) if previous else None
        change_pct = change / float(previous.close) * 100 if previous and float(previous.close) else None
        context["market_data"] = {
            "interval": "1d", "latest_bar": {"timestamp": _iso(latest.timestamp),
                "open": _number(latest.open), "high": _number(latest.high), "low": _number(latest.low),
                "close": _number(latest.close), "volume": int(latest.volume),
                "data_status": latest.data_status, "provider": latest.provider,
                "retrieved_at": _iso(latest.retrieved_at)},
            "previous_close": _number(previous.close) if previous else None,
            "change": _number(change), "change_percent": _number(change_pct),
            "observations_available": len(bars),
        }
        sources.append({"id": f"MKT-{stock.id}", "type": "market_data", "label": f"{stock.symbol} daily OHLCV",
                        "timestamp": _iso(latest.timestamp), "provider": latest.provider, "data_status": latest.data_status})
        if len(bars) >= 200:
            frame = pd.DataFrame([{"timestamp": row.timestamp, "open": float(row.open), "high": float(row.high),
                                   "low": float(row.low), "close": float(row.close), "volume": row.volume} for row in bars])
            latest_indicators = calculate_indicators(frame).iloc[-1]
            names = ["sma_20", "sma_50", "sma_200", "ema_12", "ema_26", "macd", "macd_signal",
                     "macd_histogram", "rsi_14", "adx_14", "plus_di_14", "minus_di_14", "stoch_k_14",
                     "roc_12", "atr_14", "bb_upper_20", "bb_middle_20", "bb_lower_20",
                     "historical_volatility_20", "obv", "vwap", "volume_sma_20"]
            context["technical_indicators"] = {name: _number(latest_indicators.get(name)) for name in names}
            sources.append({"id": f"IND-{stock.id}", "type": "technical_indicators",
                            "label": f"{stock.symbol} indicators calculated from stored OHLCV",
                            "timestamp": _iso(latest.timestamp), "method": "causal rolling indicators"})
    else:
        context["market_data"] = None

    prediction = db.scalar(select(StockPrediction).where(StockPrediction.stock_id == stock.id)
                           .order_by(desc(StockPrediction.created_at)).limit(1))
    if prediction:
        context["latest_prediction"] = {"horizon_trading_days": prediction.horizon, "model": prediction.model_name,
            "model_version": prediction.model_version, "reference_price": prediction.reference_price,
            "predicted_return_percent": prediction.predicted_return * 100, "predicted_price": prediction.predicted_price,
            "direction": prediction.direction, "lower_price_90": prediction.lower_price_90,
            "upper_price_90": prediction.upper_price_90, "uncertainty_return_std": prediction.uncertainty_return_std,
            "created_at": _iso(prediction.created_at), "source_timestamp": _iso(prediction.source_timestamp),
            "source_data_status": prediction.source_data_status,
            "matches_latest_market_bar": bool(bars and prediction.source_timestamp == bars[-1].timestamp)}
        sources.append({"id": f"PRED-{prediction.id}", "type": "model_forecast",
                        "label": f"{stock.symbol} {prediction.horizon}-day model forecast",
                        "timestamp": _iso(prediction.created_at), "model": prediction.model_name,
                        "model_version": prediction.model_version})

    signal = db.scalar(select(TradingSignal).where(TradingSignal.stock_id == stock.id)
                       .order_by(desc(TradingSignal.created_at)).limit(1))
    if signal:
        context["latest_research_signal"] = {"classification": signal.classification, "score": signal.score,
            "reference_price": signal.reference_price, "entry_low": signal.entry_low, "entry_high": signal.entry_high,
            "stop_loss": signal.stop_loss, "target_1": signal.target_1, "target_2": signal.target_2,
            "risk_reward": signal.risk_reward, "horizon_trading_days": signal.horizon,
            "created_at": _iso(signal.created_at), "rationale": signal.rationale,
            "matches_latest_market_bar": bool(bars and signal.source_timestamp == bars[-1].timestamp)}
        sources.append({"id": f"SIG-{signal.id}", "type": "research_signal", "label": f"{stock.symbol} research signal",
                        "timestamp": _iso(signal.created_at)})

    articles = db.scalars(select(NewsArticle).where(NewsArticle.symbol == stock.symbol)
                          .order_by(desc(NewsArticle.published_at)).limit(8)).all()
    context["recent_news"] = [{"title": item.title, "source": item.source_name, "url": item.url,
        "timestamp": _iso(item.published_at), "timestamp_type": item.timestamp_type,
        "sentiment": item.sentiment.label if item.sentiment else None,
        "sentiment_score": item.sentiment.score if item.sentiment else None, "event_tags": item.event_tags or []}
        for item in articles]
    for item in articles:
        sources.append({"id": f"NEWS-{item.id}", "type": "news_article", "label": item.title,
                        "publisher": item.source_name, "url": item.url, "timestamp": _iso(item.published_at),
                        "timestamp_type": item.timestamp_type})

    training = db.scalar(select(ModelTrainingHistory).where(ModelTrainingHistory.stock_id == stock.id)
                          .order_by(desc(ModelTrainingHistory.created_at)).limit(1))
    if training:
        context["latest_model_evaluation"] = {"model": training.model_name, "horizon_trading_days": training.horizon,
            "eligible": training.eligible, "status": training.status, "metrics": training.metrics,
            "rejection_reasons": training.rejection_reasons, "created_at": _iso(training.created_at)}
        sources.append({"id": f"EVAL-{training.id}", "type": "model_evaluation",
                        "label": f"{stock.symbol} model evaluation", "timestamp": _iso(training.created_at)})

    backtest = db.scalar(select(BacktestResult).where(BacktestResult.stock_id == stock.id)
                         .order_by(desc(BacktestResult.created_at)).limit(1))
    if backtest:
        context["latest_backtest"] = {"strategy": backtest.strategy, "metrics": backtest.metrics,
            "start": _iso(backtest.start_timestamp), "end": _iso(backtest.end_timestamp),
            "created_at": _iso(backtest.created_at), "request_config": backtest.request_config}
        sources.append({"id": f"BT-{backtest.id}", "type": "backtest",
                        "label": f"{stock.symbol} {backtest.strategy} historical simulation",
                        "timestamp": _iso(backtest.created_at)})
    return context, sources


def retrieve_context(db: Session, symbols: list[str], exchange: str) -> tuple[dict, list[dict]]:
    instruments, sources = [], []
    for symbol in symbols[:2]:
        instrument, instrument_sources = retrieve_instrument_context(db, symbol, exchange)
        instruments.append(instrument)
        sources.extend(instrument_sources)
    return {"instruments": instruments}, sources


def retrieve_portfolio_context(db: Session, user_id: int | None = None) -> tuple[dict, list[dict]]:
    """Retrieve only the authenticated user's portfolio facts."""
    query = select(Portfolio).where(Portfolio.owner_id == user_id).order_by(Portfolio.created_at.desc())
    portfolios = db.scalars(query.limit(10)).all()
    records, sources = [], []
    for portfolio in portfolios:
        summary = portfolio_summary(db, portfolio)
        risk = portfolio_risk(db, portfolio, lookback=252)
        records.append({"portfolio": summary["portfolio"], "summary": summary["summary"],
                        "holdings": summary["holdings"], "risk": risk,
                        "methodology": summary["methodology"]})
        sources.append({"id": f"PORT-{portfolio.id}", "type": "portfolio_ledger",
                        "label": f"{portfolio.name} portfolio ledger and stored-price valuation"})
    return {"portfolios": records}, sources
