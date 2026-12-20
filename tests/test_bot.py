"""Тесты webhook Telegram-бота и форматирования карточки."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.main import app
from app.models import Term
from bot.handlers import format_term_card

FAKE_UPDATE = {
    "update_id": 1001,
    "message": {
        "message_id": 1,
        "date": 1700000000,
        "chat": {"id": 42, "type": "private"},
        "text": "/start",
    },
}


@pytest.mark.asyncio
async def test_webhook_rejects_invalid_secret():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        resp_missing = await ac.post("/tg/webhook", json=FAKE_UPDATE)
        assert resp_missing.status_code == 403

        resp_wrong = await ac.post(
            "/tg/webhook",
            json=FAKE_UPDATE,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )
        assert resp_wrong.status_code == 403


@pytest.mark.asyncio
async def test_webhook_returns_503_when_bot_not_configured():
    old_bot = getattr(app.state, "bot", None)
    app.state.bot = None
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post(
                "/tg/webhook",
                json=FAKE_UPDATE,
                headers={"X-Telegram-Bot-Api-Secret-Token": settings.webhook_secret},
            )
            assert resp.status_code == 503
    finally:
        app.state.bot = old_bot


@pytest.mark.asyncio
async def test_webhook_accepts_valid_secret_and_feeds_update():
    old_bot = getattr(app.state, "bot", None)
    app.state.bot = SimpleNamespace(id=123456)
    mock_feed = AsyncMock()
    try:
        with patch("app.main.dp.feed_update", mock_feed):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                resp = await ac.post(
                    "/tg/webhook",
                    json=FAKE_UPDATE,
                    headers={
                        "X-Telegram-Bot-Api-Secret-Token": settings.webhook_secret
                    },
                )
        assert resp.status_code == 200
        assert resp.json() == {"ok": True}
        assert mock_feed.await_count == 1
    finally:
        app.state.bot = old_bot


@pytest.mark.asyncio
async def test_format_term_card_escapes_html(seeded_session: AsyncSession):
    from sqlalchemy.orm import selectinload

    term = (
        await seeded_session.execute(
            select(Term)
            .options(selectinload(Term.category), selectinload(Term.source))
            .where(Term.term_en == "browser")
        )
    ).scalar_one()
    term.definition_kk = "Веб-бет <script>alert(1)</script> ашу."
    rendered = format_term_card(term)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "<b>шолғыш</b>" in rendered
    assert "şolğyş" in rendered
