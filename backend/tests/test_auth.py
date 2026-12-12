from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    __import__("app.models")  # noqa: F401

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    def override_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def register(client: TestClient, email: str) -> str:
    response = client.post("/api/auth/register", json={
        "email": email,
        "password": "a-long-test-password-123",
    })
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


def test_register_login_and_me(client: TestClient):
    token = register(client, "Analyst@Example.com")
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "analyst@example.com"

    login = client.post("/api/auth/login", json={
        "email": "analyst@example.com",
        "password": "a-long-test-password-123",
    })
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"


def test_duplicate_registration_and_bad_login(client: TestClient):
    register(client, "analyst@example.com")
    duplicate = client.post("/api/auth/register", json={
        "email": "ANALYST@example.com",
        "password": "a-long-test-password-123",
    })
    assert duplicate.status_code == 409
    bad_login = client.post("/api/auth/login", json={
        "email": "analyst@example.com",
        "password": "incorrect-password",
    })
    assert bad_login.status_code == 401


def test_business_endpoints_require_authentication(client: TestClient):
    assert client.get("/api/market/stocks").status_code == 401
    assert client.get("/api/portfolio").status_code == 401
    assert client.post("/api/assistant/chat", json={"message": "Explain RSI"}).status_code == 401
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/assistant/status").status_code == 401


def test_portfolios_are_isolated_between_users(client: TestClient):
    token_a = register(client, "a@example.com")
    token_b = register(client, "b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    created = client.post("/api/portfolio", json={"name": "Private portfolio"}, headers=headers_a)
    assert created.status_code == 201, created.text
    portfolio_id = created.json()["portfolio"]["id"]

    own = client.get(f"/api/portfolio/{portfolio_id}", headers=headers_a)
    other = client.get(f"/api/portfolio/{portfolio_id}", headers=headers_b)
    assert own.status_code == 200
    assert other.status_code == 404
    assert client.get("/api/portfolio", headers=headers_b).json() == []


def test_invalid_token_rejected(client: TestClient):
    response = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert response.status_code == 401


def test_readiness_checks_database(client: TestClient):
    response = client.get("/api/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "connected"}


def test_assistant_conversations_are_user_scoped(client: TestClient):
    token_a = register(client, "assistant-a@example.com")
    token_b = register(client, "assistant-b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}
    created = client.post("/api/assistant/chat", headers=headers_a, json={"message": "Explain RSI"})
    assert created.status_code == 200, created.text
    conversation_id = created.json()["conversation_id"]
    own = client.get(f"/api/assistant/conversations/{conversation_id}", headers=headers_a)
    other = client.get(f"/api/assistant/conversations/{conversation_id}", headers=headers_b)
    assert own.status_code == 200
    assert other.status_code == 404


def test_production_settings_reject_development_jwt_secret():
    from pydantic import ValidationError
    from app.core.config import Settings

    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(environment="production", **{"JWT_SECRET_KEY": "dev-only-change-this-secret-before-deployment"})
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(environment="production", **{"JWT_SECRET_KEY": "replace-with-a-unique-random-secret-at-least-32-characters"})

    secure = Settings(environment="production", **{"JWT_SECRET_KEY": "a-unique-production-secret-with-more-than-32-chars"})
    assert secure.environment == "production"
