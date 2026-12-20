"""Тесты JSON API и HTML-страниц сайта KazTerm."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SearchLog, Term, TermStatus


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("query", "expected_en"),
    [
        ("шолғыш", "browser"),
        ("şolğyş", "browser"),
        ("firewall", "firewall"),
        ("браузер", "browser"),
        ("броузер", "browser"),
        ("фаервол", "firewall"),
        ("файрвол", "firewall"),
        ("брандмауер", "firewall"),
        ("брандмауэр", "firewall"),
        ("файерволл", "firewall"),
    ],
)
async def test_api_search_multilingual(
    client: AsyncClient, query: str, expected_en: str
):
    resp = await client.get("/api/search", params={"q": query})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["term_en"] == expected_en


@pytest.mark.asyncio
async def test_api_search_hides_drafts_and_logs(
    client: AsyncClient, seeded_session: AsyncSession
):
    resp = await client.get("/api/search", params={"q": "draft"})
    assert resp.status_code == 200
    assert resp.json() == []

    # Фильтр по категории не должен отдавать термины из другой категории.
    resp_cat = await client.get(
        "/api/search", params={"q": "firewall", "category": "internet"}
    )
    assert resp_cat.status_code == 200
    assert resp_cat.json() == []

    # Оба запроса должны записаться в журнал search_logs.
    count = await seeded_session.scalar(select(func.count(SearchLog.id)))
    assert count == 2


@pytest.mark.asyncio
async def test_api_feedback_and_stats(
    client: AsyncClient, seeded_session: AsyncSession
):
    browser = await seeded_session.scalar(select(Term).where(Term.term_en == "browser"))
    draft = await seeded_session.scalar(
        select(Term).where(Term.status == TermStatus.draft)
    )
    assert browser is not None and draft is not None

    # Черновик недоступен по API и на сайте.
    assert (await client.get(f"/api/terms/{draft.id}")).status_code == 404
    assert (await client.get(f"/term/{draft.id}")).status_code == 404

    # Оценка проверенного термина сохраняется.
    fb = await client.post(
        "/api/feedback", json={"term_id": browser.id, "useful": True}
    )
    assert fb.status_code == 201
    assert fb.json()["channel"] == "web"

    await client.get("/api/search", params={"q": "browser"})

    stats = (await client.get("/api/stats")).json()
    assert stats["total_verified"] == 2
    assert stats["total_draft"] == 1
    assert stats["total_searches"] == 1
    assert stats["found_rate"] == 100.0
    assert stats["useful_rate"] == 100.0


@pytest.mark.asyncio
async def test_api_categories_and_random(client: AsyncClient):
    cats = (await client.get("/api/categories")).json()
    assert len(cats) == 2
    assert sum(c["term_count"] for c in cats) == 2

    rnd = await client.get("/api/random")
    assert rnd.status_code == 200
    assert rnd.json()["status"] == "verified"


@pytest.mark.asyncio
async def test_html_pages_render(
    client: AsyncClient, seeded_session: AsyncSession
):
    browser = await seeded_session.scalar(select(Term).where(Term.term_en == "browser"))
    assert browser is not None

    for url in ("/", f"/term/{browser.id}", "/category/internet", "/about", "/stats"):
        resp = await client.get(url)
        assert resp.status_code == 200, url
        assert 'lang="kk"' in resp.text
