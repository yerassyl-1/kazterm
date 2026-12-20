"""Telegram-бот KazTerm (aiogram 3): работает через webhook в FastAPI или через polling локально.

Бот не содержит собственных SQL-запросов — все данные берутся через app.crud.
Локальный запуск в режиме polling:
    python -m bot.handlers --polling
"""

import asyncio
import html
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

# Позволяем запускать модуль напрямую из командной строки.
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import crud
from app.config import settings
from app.db import SessionLocal
from app.models import Channel, Term

router = Router(name="kazterm")
dp = Dispatcher()
dp.include_router(router)


def format_term_card(term: Term) -> str:
    """Форматирует карточку термина в безопасном HTML для Telegram."""
    e = html.escape
    lines = [
        f"<b>{e(term.term_kk)}</b>",
        f"<i>{e(term.term_kk_latin)}</i>",
        "",
        f"🇬🇧 <b>EN:</b> {e(term.term_en)}",
        f"🇷🇺 <b>RU:</b> {e(term.term_ru)}",
    ]
    if getattr(term, "aliases", None):
        lines.append(f"🔎 <b>Синонимдер:</b> {e(term.aliases)}")
    lines += [
        f"📂 <b>Санат:</b> {e(term.category.name_kk)}",
        f"🏷 <b>Жасалу жолы:</b> {e(term.formation_label_kk)}",
        "",
        f"<b>Анықтама:</b> {e(term.definition_kk)}",
        f"<b>Мысал:</b> <i>{e(term.example_kk)}</i>",
    ]
    if term.source:
        lines.append(f"<b>Дереккөз:</b> {e(term.source.title)}")
    return "\n".join(lines)


def term_keyboard(term_id: int) -> InlineKeyboardMarkup:
    """Кнопки под карточкой: ссылка на сайт (если HTTPS) и оценка 👍/👎."""
    rows: list[list[InlineKeyboardButton]] = []
    if settings.base_url.startswith("https://"):
        url = f"{settings.base_url.rstrip('/')}/term/{term_id}"
        rows.append([InlineKeyboardButton(text="🌐 Сайтта ашу", url=url)])
    rows.append(
        [
            InlineKeyboardButton(text="👍 Пайдалы", callback_data=f"fb:{term_id}:1"),
            InlineKeyboardButton(
                text="👎 Жетілдіру керек", callback_data=f"fb:{term_id}:0"
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _terms_list_keyboard(terms: list[Term]) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(
                text=f"{t.term_kk} ({t.term_en})",
                callback_data=f"term:{t.id}",
            )
        ]
        for t in terms
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    await message.answer(
        f"Сәлем! Бұл — <b>{html.escape(settings.app_name)}</b>, қазақ тіліндегі "
        "цифрлық (IT) терминдер дерекқорының боты.\n\n"
        "Кез келген терминді қазақша, ағылшынша немесе орысша жазып жіберіңіз "
        "(мысалы: <i>шолғыш</i>, <i>firewall</i>, <i>пароль</i>).\n\n"
        "Командалар:\n"
        "/categories — санаттар бойынша қарау\n"
        "/random — кездейсоқ термин\n"
        "/help — көмек"
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "<b>Қалай пайдалану керек?</b>\n"
        "• Іздеу үшін терминнің атауын (қазақша, латынша, ағылшынша не орысша) жазыңыз.\n"
        "• /categories — 6 тақырыптық санат бойынша тізім.\n"
        "• /random — кездейсоқ термин карточкасын алу.\n"
        "• Карточка астындағы 👍/👎 батырмалары арқылы баға қалдыруға болады."
    )


@router.message(Command("categories"))
async def cmd_categories(message: Message) -> None:
    async with SessionLocal() as session:
        cats = await crud.list_categories(session)

    if not cats:
        await message.answer("Санаттар әлі қосылмаған.")
        return

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{c['name_kk']} ({c['term_count']})",
                    callback_data=f"cat:{c['slug']}",
                )
            ]
            for c in cats
        ]
    )
    await message.answer("Санатты таңдаңыз:", reply_markup=keyboard)


@router.message(Command("random"))
async def cmd_random(message: Message) -> None:
    async with SessionLocal() as session:
        term = await crud.random_term(session, daily=False)

    if term is None:
        await message.answer("Дерекқорда әзірге тексерілген термин жоқ.")
        return
    await message.answer(format_term_card(term), reply_markup=term_keyboard(term.id))


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(callback: CallbackQuery) -> None:
    slug = (callback.data or "").split(":", 1)[1]
    async with SessionLocal() as session:
        cat = await crud.get_category_by_slug(session, slug)
        terms = await crud.terms_by_category(session, slug, limit=20)

    await callback.answer()
    if callback.message is None:
        return
    if cat is None or not terms:
        await callback.message.answer("Бұл санатта әзірге тексерілген термин жоқ.")
        return

    await callback.message.answer(
        f"<b>{html.escape(cat.name_kk)}</b> санатындағы терминдер (алғашқы {len(terms)}):",
        reply_markup=_terms_list_keyboard(terms),
    )


@router.callback_query(F.data.startswith("term:"))
async def cb_term(callback: CallbackQuery) -> None:
    raw_id = (callback.data or "").split(":", 1)[1]
    if not raw_id.isdigit():
        await callback.answer("Қате сұрау.", show_alert=True)
        return

    async with SessionLocal() as session:
        term = await crud.get_term(session, int(raw_id), include_draft=False)

    await callback.answer()
    if callback.message is None:
        return
    if term is None:
        await callback.message.answer("Термин табылмады.")
        return

    await callback.message.answer(
        format_term_card(term), reply_markup=term_keyboard(term.id)
    )


@router.callback_query(F.data.startswith("fb:"))
async def cb_feedback(callback: CallbackQuery) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not parts[1].isdigit() or parts[2] not in ("0", "1"):
        await callback.answer("Қате дерек.", show_alert=True)
        return

    term_id = int(parts[1])
    useful = parts[2] == "1"
    async with SessionLocal() as session:
        fb = await crud.create_feedback(
            session, term_id=term_id, useful=useful, channel=Channel.bot
        )

    if fb is None:
        await callback.answer("Термин табылмады.", show_alert=True)
        return
    await callback.answer("Пікіріңіз сақталды. Рақмет!", show_alert=False)


@router.message(F.text)
async def handle_search(message: Message) -> None:
    query = (message.text or "").strip()
    if not query or query.startswith("/"):
        return

    async with SessionLocal() as session:
        terms = await crud.search_terms(
            session, q=query, limit=10, channel=Channel.bot, log=True
        )

    if not terms:
        await message.answer("Табылмады. Басқаша жазып көріңіз.")
        return

    if len(terms) == 1:
        term = terms[0]
        await message.answer(
            format_term_card(term), reply_markup=term_keyboard(term.id)
        )
        return

    await message.answer(
        f"«{html.escape(query)}» бойынша {len(terms)} термин табылды. Біреуін таңдаңыз:",
        reply_markup=_terms_list_keyboard(terms),
    )


def create_bot(token: str) -> Bot:
    """Создаёт экземпляр Bot с HTML-разметкой по умолчанию."""
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))


async def _run_polling() -> None:
    if not settings.bot_token:
        print("Укажите BOT_TOKEN в файле .env, чтобы запустить бота в режиме polling.")
        sys.exit(1)
    bot = create_bot(settings.bot_token)
    try:
        # Снимаем webhook перед локальным polling, чтобы Telegram не слал обновления в оба места.
        await bot.delete_webhook(drop_pending_updates=False)
        print("KazTerm бот запущен в режиме polling. Остановка: Ctrl+C")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    if "--polling" in sys.argv:
        asyncio.run(_run_polling())
    else:
        print("Запуск локального режима: python -m bot.handlers --polling")
