"""End-to-end API acceptance tests using deterministic synthetic fixtures.

Synthetic OHLCV exists only inside tests. It is never loaded by application
runtime code or represented as real market data.
"""
from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.market import MarketBar, Stock


@pytest.fixture
def client_and_seed() -> Generator[tuple[TestClient, dict], None, None]:
    __import__("app.models")  # noqa: F401

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        stock = Stock(
            symbol="E2ETEST", name="Acceptance Fixture Ltd", exchange="NSE",
            currency="INR", data_provider="test_fixture",
        )
        session.add(stock)
        session.flush()
        now = datetime.now(timezone.utc)
        start = now - timedelta(days=400)
        # Deterministic test-only price path with a small cyclical component.
        for index in range(260):
            close = 100.0 + index * 0.12 + 2.0 * np.sin(index / 8.0)
            previous = 100.0 + max(index - 1, 0) * 0.12 + 2.0 * np.sin(max(index - 1, 0) / 8.0)
            stamp = start + timedelta(days=index)
            session.add(MarketBar(
                stock_id=stock.id,
                timestamp=stamp,
                interval="1d",
                open=float(previous),
                high=float(max(previous, close) + 1.0),
                low=float(min(previous, close) - 1.0),
                close=float(close),
                volume=100_000 + index,
                provider="test_fixture",
                retrieved_at=now,
                data_status="historical",
            ))
        session.commit()
        seeded = {"symbol_id": stock.id, "start": start, "end": start + timedelta(days=259)}

    def override_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client, seeded
    app.dependency_overrides.clear()
    engine.dispose()


def _register(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/auth/register", json={
        "email": email,
        "password": "acceptance-test-password-2026",
    })
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_authenticated_market_to_portfolio_and_backtest_workflow(client_and_seed):
    client, dates = client_and_seed
    headers = _register(client, "acceptance@example.com")

    stocks = client.get("/api/market/stocks", headers=headers)
    assert stocks.status_code == 200
    assert any(row["symbol"] == "E2ETEST" for row in stocks.json())

    history = client.get(
        "/api/market/stocks/E2ETEST/history?exchange=NSE&interval=1d&limit=500",
        headers=headers,
    )
    assert history.status_code == 200
    assert history.json()["count"] == 260
    assert history.json()["data_status"] == "historical"
    assert history.json()["provider"] == "test_fixture"

    indicators = client.get(
        "/api/market/stocks/E2ETEST/indicators?exchange=NSE&interval=1d&limit=500",
        headers=headers,
    )
    assert indicators.status_code == 200
    assert indicators.json()["count"] == 260
    assert indicators.json()["latest"]["rsi_14"] is not None

    portfolio = client.post("/api/portfolio", headers=headers, json={"name": "Acceptance Portfolio"})
    assert portfolio.status_code == 201, portfolio.text
    portfolio_id = portfolio.json()["portfolio"]["id"]

    transaction = client.post(
        f"/api/portfolio/{portfolio_id}/transactions",
        headers=headers,
        json={
            "symbol": "E2ETEST", "exchange": "NSE", "side": "BUY",
            "quantity": "5", "price": "110", "fees": "2",
            "executed_at": dates["start"].isoformat(),
        },
    )
    assert transaction.status_code == 201, transaction.text

    # A backdated sale before the purchase must be rejected even if the
    # current ledger has enough quantity at today's date.
    backdated_sale = client.post(
        f"/api/portfolio/{portfolio_id}/transactions",
        headers=headers,
        json={
            "symbol": "E2ETEST", "exchange": "NSE", "side": "SELL",
            "quantity": "1", "price": "115", "fees": "0",
            "executed_at": (dates["start"] - timedelta(days=1)).isoformat(),
        },
    )
    assert backdated_sale.status_code == 422

    portfolio_detail = client.get(f"/api/portfolio/{portfolio_id}", headers=headers)
    assert portfolio_detail.status_code == 200
    assert portfolio_detail.json()["holdings"][0]["symbol"] == "E2ETEST"

    backtest = client.post(
        "/api/backtest",
        headers=headers,
        json={
            "symbol": "E2ETEST", "exchange": "NSE", "interval": "1d",
            "start": dates["start"].isoformat(), "end": dates["end"].isoformat(),
            "strategy": "sma_crossover", "initial_capital": 100_000,
            "transaction_cost_bps": 10, "slippage_bps": 5,
            "position_fraction": 0.5, "fast_window": 10, "slow_window": 30,
        },
    )
    assert backtest.status_code == 200, backtest.text
    assert backtest.json()["data_provider"] == "test_fixture"
    assert "metrics" in backtest.json()

    news = client.get("/api/news?symbol=E2ETEST", headers=headers)
    assert news.status_code == 200
    assert news.json()["items"] == []


def test_user_isolation_and_protected_research_endpoints(client_and_seed):
    client, _ = client_and_seed
    owner_headers = _register(client, "owner-e2e@example.com")
    other_headers = _register(client, "other-e2e@example.com")

    portfolio = client.post("/api/portfolio", headers=owner_headers, json={"name": "Private"})
    portfolio_id = portfolio.json()["portfolio"]["id"]
    assert client.get(f"/api/portfolio/{portfolio_id}", headers=other_headers).status_code == 404

    for path in (
        "/api/market/stocks",
        "/api/models",
        "/api/models/history",
        "/api/signals",
        "/api/backtest/history",
        "/api/news",
    ):
        assert client.get(path).status_code == 401, path


def test_readiness_and_health_are_available_without_auth(client_and_seed):
    client, _ = client_and_seed
    assert client.get("/api/health").status_code == 200
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "connected"}
