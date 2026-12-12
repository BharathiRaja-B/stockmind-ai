from datetime import datetime, timezone, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.market import MarketBar, Stock
from app.models.portfolio import Portfolio, PortfolioTransaction
from app.portfolio.service import portfolio_summary, portfolio_risk, position_ledger


@pytest.fixture
def db_session():
    import app.models  # noqa: F401
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def seed_portfolio(db):
    stock = Stock(symbol="TST", name="Test Co", exchange="NSE", currency="INR")
    portfolio = Portfolio(name="Long term", base_currency="INR")
    db.add_all([stock, portfolio])
    db.flush()
    return portfolio, stock


def test_weighted_average_cost_includes_buy_and_sell_fees():
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    class Tx:
        def __init__(self, side, quantity, price, fees, stock_id=1):
            self.side, self.quantity, self.price, self.fees, self.stock_id = side, quantity, price, fees, stock_id
    ledger = position_ledger([
        Tx("BUY", 10, 100, 10), Tx("BUY", 10, 120, 10), Tx("SELL", 5, 130, 5)
    ])
    position = ledger[1]
    assert position["quantity"] == 15
    assert position["cost_basis"] == pytest.approx(1665)
    assert position["average_cost"] == pytest.approx(111)
    assert position["realized_pnl"] == pytest.approx(90)


def test_sell_cannot_create_short_position():
    class Tx:
        stock_id = 1
        def __init__(self, side, quantity):
            self.side, self.quantity, self.price, self.fees = side, quantity, 100, 0
    with pytest.raises(ValueError, match="oversells"):
        position_ledger([Tx("SELL", 1)])


def test_summary_uses_latest_stored_close_and_reports_missing_marks(db_session):
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add_all([
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY", quantity=10,
                             price=100, fees=10, executed_at=stamp),
        MarketBar(stock_id=stock.id, timestamp=stamp, interval="1d", open=100, high=105, low=99,
                  close=104, volume=1000, provider="fixture", retrieved_at=stamp, data_status="historical"),
    ])
    db_session.commit()
    result = portfolio_summary(db_session, portfolio)
    assert result["summary"]["total_invested"] == pytest.approx(1010)
    assert result["summary"]["current_market_value"] == pytest.approx(1040)
    assert result["summary"]["unrealized_pnl"] == pytest.approx(30)
    assert result["holdings"][0]["data_status"] == "historical"


def test_unpriced_holding_is_not_assigned_fake_value(db_session):
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add(PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY",
        quantity=2, price=50, fees=0, executed_at=stamp))
    db_session.commit()
    result = portfolio_summary(db_session, portfolio)
    assert result["holdings"][0]["current_price"] is None
    assert result["summary"]["unpriced_holdings"] == 1
    assert result["summary"]["current_market_value"] == 0


def test_risk_requires_sufficient_aligned_history(db_session):
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    db_session.add(PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY",
        quantity=1, price=100, fees=0, executed_at=stamp))
    for i in range(8):
        when = stamp + timedelta(days=i)
        close = 100 + i
        db_session.add(MarketBar(stock_id=stock.id, timestamp=when, interval="1d", open=close,
            high=close+1, low=close-1, close=close, volume=1000, provider="fixture",
            retrieved_at=when, data_status="historical"))
    db_session.commit()
    result = portfolio_risk(db_session, portfolio, lookback=20)
    assert result["available"] is False
    assert "20 aligned" in result["reason"]


def test_portfolio_routes_registered():
    from app.main import app
    paths = {route.path for route in app.routes}
    assert "/api/portfolio" in paths
    assert "/api/portfolio/{portfolio_id}/risk" in paths
    assert "/api/portfolio/{portfolio_id}/watchlist" in paths


def test_assistant_can_answer_from_local_portfolio_ledger(db_session, monkeypatch):
    from app.assistant.service import chat
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "llm_provider", "none")
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add_all([
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY", quantity=2,
                             price=50, fees=0, executed_at=stamp),
        MarketBar(stock_id=stock.id, timestamp=stamp, interval="1d", open=50, high=53, low=49,
                  close=52, volume=1000, provider="fixture", retrieved_at=stamp, data_status="historical"),
    ])
    db_session.commit()
    result = chat(db_session, message="How is my portfolio performing?", symbols=[], exchange="NSE",
                  mode="beginner", conversation_id=None)
    assert "market value 104.00" in result["answer"]
    assert any(source["type"] == "portfolio_ledger" for source in result["sources"])


def test_total_return_uses_net_cash_contributions_after_partial_sale(db_session):
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add_all([
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY", quantity=10,
                             price=100, fees=10, executed_at=stamp),
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="SELL", quantity=4,
                             price=120, fees=5, executed_at=stamp + timedelta(days=1)),
        MarketBar(stock_id=stock.id, timestamp=stamp + timedelta(days=2), interval="1d", open=125,
                  high=126, low=124, close=125, volume=1000, provider="fixture",
                  retrieved_at=stamp + timedelta(days=2), data_status="historical"),
    ])
    db_session.commit()
    result = portfolio_summary(db_session, portfolio)
    assert result["summary"]["net_capital_contributed"] == pytest.approx(535)
    assert result["summary"]["total_pnl"] == pytest.approx(215)
    assert result["summary"]["total_return_pct"] == pytest.approx(215 / 535 * 100)


def test_fully_closed_position_still_contributes_realized_pnl(db_session):
    portfolio, stock = seed_portfolio(db_session)
    stamp = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db_session.add_all([
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="BUY", quantity=2,
                             price=100, fees=2, executed_at=stamp),
        PortfolioTransaction(portfolio_id=portfolio.id, stock_id=stock.id, side="SELL", quantity=2,
                             price=120, fees=2, executed_at=stamp + timedelta(days=1)),
    ])
    db_session.commit()
    result = portfolio_summary(db_session, portfolio)
    assert result["holdings"] == []
    assert result["summary"]["realized_pnl"] == pytest.approx(36)
    assert result["summary"]["current_market_value"] == 0
