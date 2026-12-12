from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_compose_frontend_origin_is_present_in_env_example():
    values = {}
    for line in (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    origins = values["CORS_ORIGINS"].split(",")
    assert "http://localhost:5173" in origins
    assert "http://localhost:8080" in origins


def test_production_settings_reject_wildcard_cors():
    with pytest.raises(ValidationError, match="Wildcard CORS"):
        Settings(
            environment="production",
            **{"JWT_SECRET_KEY": "a-production-secret-with-more-than-thirty-two-characters"},
            cors_origins="*,https://app.example",
        )


def test_compose_requires_secrets_and_binds_services_to_loopback():
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD" in compose
    assert "JWT_SECRET_KEY:?Set JWT_SECRET_KEY" in compose
    assert '127.0.0.1:8000:8000' in compose
    assert '127.0.0.1:5432:5432' in compose
    assert '127.0.0.1:8080:80' in compose


def test_render_postgres_urls_are_normalized_for_psycopg3():
    assert Settings(database_url="postgres://user:pass@host/db").database_url == (
        "postgresql+psycopg://user:pass@host/db"
    )
    assert Settings(database_url="postgresql://user:pass@host/db").database_url == (
        "postgresql+psycopg://user:pass@host/db"
    )


def test_render_blueprint_uses_persistent_model_storage_and_correct_api_origin():
    blueprint = (PROJECT_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "name: stockmind-ai-api" in blueprint
    assert "name: stockmind-ai-web" in blueprint
    assert "https://stockmind-ai-api.onrender.com/api" in blueprint
    assert "https://stockmind-ai-web.onrender.com" in blueprint
    assert "mountPath: /var/data" in blueprint
    assert "STOCKMIND_ARTIFACT_DIR" in blueprint
    assert "plan: basic-256mb" in blueprint
