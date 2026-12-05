"""Verification tests for Supabase/Render/Vercel deployment configuration & SQLite migration."""

import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import Settings
from scripts.migrate_sqlite_to_postgres import _coerce_value, _normalize_pg_url
from sqlalchemy import Boolean, JSON


def test_settings_normalizes_postgres_url_and_blocks_sqlite_in_production():
    s1 = Settings(
        APP_ENV="production",
        DATABASE_URL="postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres",
        JWT_SECRET_KEY="a" * 40,
        ACCESS_CODE_HMAC_SECRET="b" * 40,
    )
    assert s1.normalized_database_url.startswith("postgresql+psycopg://")
    s1.validate_production_secrets()

    s_bare = Settings(
        APP_ENV="production",
        DATABASE_URL="postgresql://user:pass@db.proj.supabase.co:5432/postgres",
        JWT_SECRET_KEY="a" * 40,
        ACCESS_CODE_HMAC_SECRET="b" * 40,
    )
    assert s_bare.normalized_database_url.startswith("postgresql+psycopg://")

    s_sqlite_prod = Settings(
        APP_ENV="production",
        DATABASE_URL="sqlite:///./brightinfotech_local.db",
        JWT_SECRET_KEY="a" * 40,
        ACCESS_CODE_HMAC_SECRET="b" * 40,
    )
    with pytest.raises(RuntimeError, match="SQLite"):
        s_sqlite_prod.validate_production_secrets()

    s_cors = Settings(
        FRONTEND_URL="https://brightinfotech.vercel.app/",
        CORS_ORIGINS="https://custom.brightinfotech.edu",
    )
    assert "https://brightinfotech.vercel.app" in s_cors.cors_origins_list
    assert "https://custom.brightinfotech.edu" in s_cors.cors_origins_list


def test_sqlite_to_postgres_migration_coercion_and_dry_run():
    assert _normalize_pg_url("postgres://u:p@h:5432/d") == "postgresql+psycopg://u:p@h:5432/d"
    assert _coerce_value(1, Boolean()) is True
    assert _coerce_value(0, Boolean()) is False
    assert _coerce_value('["a", "b"]', JSON()) == ["a", "b"]

    local_db = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "brightinfotech_local.db"))
    if os.path.exists(local_db):
        from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres

        dry = migrate_sqlite_to_postgres(
            local_db,
            "postgresql+psycopg://user:pass@localhost:5432/postgres",
            dry_run=True,
        )
        assert dry["admins"]["source"] >= 1
        assert dry["exams"]["source"] >= 0
