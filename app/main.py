"""Точка входа FastAPI-приложения KazTerm.

Объединяет в одном сервисе:
- веб-сайт (Jinja2) и JSON API;
- админ-панель SQLAdmin (/admin);
- webhook Telegram-бота (aiogram 3, POST /tg/webhook).
"""

import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram import Bot
from aiogram.types import Update
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from app.admin import setup_admin
from app.config import settings
from app.db import engine
from app.routers import api, feedback, pages
from bot.handlers import create_bot, dp

logger = logging.getLogger(__name__)
STATIC_DIR = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """При старте регистрирует webhook бота (если заданы BOT_TOKEN и BASE_URL)."""
    bot: Bot | None = None
    if settings.bot_token:
        bot = create_bot(settings.bot_token)
        app.state.bot = bot
        if settings.base_url.startswith("https://"):
            webhook_url = f"{settings.base_url.rstrip('/')}/tg/webhook"
            try:
                await bot.set_webhook(
                    url=webhook_url,
                    secret_token=settings.webhook_secret,
                    drop_pending_updates=True,
                )
                logger.info("Telegram webhook установлен: %s", webhook_url)
            except Exception as exc:
                logger.warning("Не удалось установить webhook: %s", exc)
    else:
        app.state.bot = None

    yield

    if bot is not None:
        await bot.session.close()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

# Статические файлы (CSS/JS)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Роутеры API, обратной связи и HTML-страниц
app.include_router(api.router)
app.include_router(feedback.router)
app.include_router(pages.router)

# Защищённая админ-панель на /admin
setup_admin(app, engine)


@app.get("/health")
async def health() -> dict[str, str]:
    """Проверка работоспособности сервиса (используется Render и тестами)."""
    return {"status": "ok", "app": settings.app_name}


@app.post("/tg/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Принимает обновления от Telegram и передаёт их в Dispatcher aiogram."""
    if not x_telegram_bot_api_secret_token or not hmac.compare_digest(
        x_telegram_bot_api_secret_token, settings.webhook_secret
    ):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")

    bot: Bot | None = getattr(request.app.state, "bot", None)
    if bot is None:
        raise HTTPException(status_code=503, detail="Telegram bot is not configured")

    payload = await request.json()
    update = Update.model_validate(payload, context={"bot": bot})
    await dp.feed_update(bot, update)
    return {"ok": True}
