"""Подключение к БД: локально SQLite, в продакшене Neon/Supabase PostgreSQL."""

from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings


def normalize_database_url(raw_url: str) -> tuple[str, dict]:
    """Приводит URL к async-драйверу и подбирает connect_args для Neon и Supabase.

    - SQLite остаётся без изменений.
    - Neon: `postgresql://...?sslmode=require` -> `postgresql+asyncpg://...` + ssl='require'
      (драйвер asyncpg не понимает параметр `sslmode` напрямую в query string).
    - Supabase Transaction pooler (порт 6543): отключаем statement cache.
    """
    if raw_url.startswith("sqlite"):
        return raw_url, {}

    url = raw_url
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    connect_args: dict = {}

    # Переносим sslmode в connect_args["ssl"], который понимает asyncpg.
    if "sslmode" in query:
        sslmode = query.pop("sslmode")[0]
        if sslmode in ("require", "verify-ca", "verify-full"):
            connect_args["ssl"] = "require"
    elif "neon.tech" in (parsed.hostname or ""):
        connect_args["ssl"] = "require"

    # Несовместимые с asyncpg параметры убираем из URL.
    query.pop("channel_binding", None)

    # Для Supabase Transaction pooler (порт 6543) отключаем кеш prepared statements.
    if parsed.port == 6543:
        connect_args["statement_cache_size"] = 0

    new_query = urlencode(query, doseq=True)
    clean_url = urlunparse(parsed._replace(query=new_query))
    return clean_url, connect_args


def create_app_engine(database_url: str | None = None) -> AsyncEngine:
    """Создаёт асинхронный движок SQLAlchemy для указанного или настроенного URL."""
    url, connect_args = normalize_database_url(database_url or settings.database_url)
    return create_async_engine(url, connect_args=connect_args, future=True)


engine: AsyncEngine = create_app_engine()
SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_session():
    """Зависимость FastAPI: выдаёт асинхронную сессию БД на время запроса."""
    async with SessionLocal() as session:
        yield session
