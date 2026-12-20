"""Проверка точки здоровья /health и нормализации URL БД."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import normalize_database_url
from app.main import app


@pytest.mark.asyncio
async def test_health_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_normalize_neon_url():
    url, args = normalize_database_url(
        "postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require"
    )
    assert url == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb"
    assert args == {"ssl": "require"}


def test_normalize_supabase_pooler_url():
    url, args = normalize_database_url(
        "postgres://user:pass@aws-0.pooler.supabase.com:6543/postgres"
    )
    assert url.startswith("postgresql+asyncpg://")
    assert args["statement_cache_size"] == 0


def test_normalize_sqlite_url():
    url, args = normalize_database_url("sqlite+aiosqlite:///./dev.db")
    assert url == "sqlite+aiosqlite:///./dev.db"
    assert args == {}
