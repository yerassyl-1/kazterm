"""Тесты защиты админ-панели SQLAdmin (/admin)."""

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app


@pytest.mark.asyncio
async def test_admin_requires_login():
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as ac:
        resp = await ac.get("/admin/term/list")
        assert resp.status_code in (302, 303, 307)
        assert "/admin/login" in resp.headers.get("location", "")

        login_page = await ac.get("/admin/login")
        assert login_page.status_code == 200


@pytest.mark.asyncio
async def test_admin_login_rejects_wrong_and_accepts_valid():
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://test", follow_redirects=False
    ) as ac:
        bad = await ac.post(
            "/admin/login",
            data={"username": settings.admin_user, "password": "wrong-password"},
        )
        assert bad.status_code == 400 or "/admin/login" in bad.headers.get("location", "")

        good = await ac.post(
            "/admin/login",
            data={
                "username": settings.admin_user,
                "password": settings.admin_password,
            },
        )
        assert good.status_code in (302, 303)
        assert good.headers.get("location", "").endswith("/admin/")
