"""Deployment preflight: validate required secrets, DB connectivity and migrations.

Run from the backend directory after configuring .env and applying Alembic:
    python scripts/preflight.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app.core.config import get_settings


def main() -> int:
    settings = get_settings()
    checks: list[tuple[str, bool, str]] = []

    checks.append(("environment configuration", True, settings.environment))
    checks.append(("JWT secret", len(settings.jwt_secret_key) >= 32 and not settings.jwt_secret_key.startswith("dev-only"),
                   "configured" if len(settings.jwt_secret_key) >= 32 else "too short"))
    checks.append(("CORS origins", bool(settings.cors_origin_list) and "*" not in settings.cors_origin_list,
                   ", ".join(settings.cors_origin_list)))
    if settings.llm_provider.lower() not in {"", "none", "disabled", "off"}:
        checks.append(("LLM credentials", bool(settings.llm_api_key),
                       "configured" if settings.llm_api_key else "provider enabled but API key missing"))

    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            checks.append(("database connectivity", True, "SELECT 1 succeeded"))
            current = MigrationContext.configure(connection).get_current_revision()
            config = Config("alembic.ini")
            head = ScriptDirectory.from_config(config).get_current_head()
            checks.append(("database migration", current == head,
                           f"current={current or 'none'}, expected_head={head}"))
    except Exception as exc:  # report type only; do not leak credentials/DSNs
        checks.append(("database connectivity/migration", False, type(exc).__name__))
    finally:
        engine.dispose()

    for name, passed, detail in checks:
        print(f"{'PASS' if passed else 'FAIL'}  {name}: {detail}")
    failed = [name for name, passed, _ in checks if not passed]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
