"""Общие фикстуры pytest: изолированная БД SQLite в памяти и HTTP-клиент."""

import sys
from pathlib import Path

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.db import get_session
from app.main import app
from app.models import Base, Category, FormationType, Source, Term, TermStatus
from app.translit import to_latin


@pytest_asyncio.fixture
async def db_session() -> AsyncSession:
    """Создаёт чистую БД в памяти для каждого теста и закрывает её после."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest_asyncio.fixture
async def seeded_session(db_session: AsyncSession) -> AsyncSession:
    """БД с 2 проверенными и 1 черновиковым термином для тестов API/страниц."""
    cat_net = Category(
        slug="internet",
        name_kk="Интернет және желілер",
        name_ru="Интернет и сети",
        name_en="Internet & Networks",
    )
    cat_sec = Category(
        slug="security",
        name_kk="Киберқауіпсіздік",
        name_ru="Кибербезопасность",
        name_en="Cybersecurity",
    )
    src = Source(title="termincom.kz", url="https://termincom.kz")
    db_session.add_all([cat_net, cat_sec, src])
    await db_session.flush()

    db_session.add_all(
        [
            Term(
                term_kk="шолғыш",
                term_kk_latin=to_latin("шолғыш"),
                term_en="browser",
                term_ru="браузер",
                aliases="браузер, веб-браузер, броузер",
                definition_kk="Веб-беттерді көруге арналған бағдарлама.",
                example_kk="Мен жаңа шолғыш орнаттым.",
                formation_type=FormationType.kalka,
                status=TermStatus.verified,
                category_id=cat_net.id,
                source_id=src.id,
            ),
            Term(
                term_kk="желіаралық қалқан",
                term_kk_latin=to_latin("желіаралық қалқан"),
                term_en="firewall",
                term_ru="межсетевой экран",
                aliases="фаервол, файрвол, брандмауэр, брандмауер, сетевой экран",
                definition_kk="Желі трафигін сүзетін қорғаныс құралы.",
                example_kk="Желіаралық қалқан шабуылды тоқтатты.",
                formation_type=FormationType.kalka,
                status=TermStatus.verified,
                category_id=cat_sec.id,
                source_id=src.id,
            ),
            Term(
                term_kk="қаралама термин",
                term_kk_latin=to_latin("қаралама термин"),
                term_en="draft term",
                term_ru="черновой термин",
                definition_kk="Бұл термин әлі тексерілмеген.",
                example_kk="Мысал.",
                formation_type=FormationType.tol,
                status=TermStatus.draft,
                category_id=cat_net.id,
            ),
        ]
    )
    await db_session.commit()
    return db_session


@pytest_asyncio.fixture
async def client(seeded_session: AsyncSession) -> AsyncClient:
    """HTTP-клиент FastAPI с подменённой тестовой сессией БД."""

    async def _override():
        yield seeded_session

    app.dependency_overrides[get_session] = _override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()
