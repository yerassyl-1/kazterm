# EXPLAIN.md — пояснения к коду KazTerm для защиты (У2)

Этот файл поможет уверенно объяснить архитектуру проекта на устной защите Assignment 2 и Final.

## 1. `app/config.py` — конфигурация
- Хранит настройки (`DATABASE_URL`, `BOT_TOKEN`, `BASE_URL`, `WEBHOOK_SECRET`, `ADMIN_USER`, `ADMIN_PASSWORD`, `SECRET_KEY`) в `.env`, а не в коде (`pydantic-settings`).
- **На защите:** «Секреты (токен бота, пароль админа, адрес базы) вынесены в переменные окружения и не попадают в GitHub».

## 2. `app/db.py` — подключение к базе данных
- Асинхронный SQLAlchemy 2.0: локально и в тестах — **SQLite** (`aiosqlite`), в облаке — **PostgreSQL** (`asyncpg`, Neon).
- `normalize_database_url()` автоматически переводит `postgresql://...?sslmode=require` в `postgresql+asyncpg://` + `ssl="require"`. Для Supabase Transaction pooler (порт 6543) отключает `statement_cache_size`.
- **На защите:** «Код не привязан к одной СУБД: те же модели работают в SQLite и в облачном PostgreSQL».

## 3. `app/models.py` — схема базы (ER-диаграмма)
5 нормализованных таблиц:
1. `categories` — 6 тематических категорий (1:N с `terms`).
2. `sources` — источники подтверждения терминов (1:N с `terms`).
3. `terms` — карточки терминов: `term_kk`, `term_kk_latin`, `term_en`, `term_ru`, `definition_kk`, `example_kk`, `formation_type` (`kirme / kalka / tol / aralas`), `status` (`draft / verified`), `audio_url`, внешние ключи `category_id`, `source_id`. Ограничение `UniqueConstraint(term_kk, term_en)` запрещает дубли.
4. `search_logs` — каждый поиск (`query`, `found`, `channel`: `web/bot`, дата).
5. `feedbacks` — оценки пользователей (`term_id`, `useful`, `comment`, `channel`).
- **На защите:** «На сайт и в бот попадают только проверенные термины (`verified`). `search_logs` и `feedbacks` дают честные метрики тестирования».

## 4. `alembic/` — миграции схемы
- `alembic/env.py` настроен на async и сам читает `settings.database_url` через `normalize_database_url()`. При деплое команда `alembic upgrade head` создаёт таблицы в Neon.

## 5. `app/translit.py` — транслитерация (2021)
- Единый словарь `CYR_TO_LAT` переводит кириллицу в латиницу (проект апреля 2021 г.: `ә→ä, ө→ö, ү→ü, ұ→ū, ғ→ğ, ш→ş, ң→ñ, і→ı, и/й→i, ы→y`).
- Дополнительно обрабатывает сочетания `ия→ia`, `ию→iu` (чтобы `құпиясөз` давал `qūpiasöz`, без двойного `ii`).

## 6. `scripts/import_terms.py` — импорт CSV
- Идемпотентный upsert по `(term_kk, term_en)`: повторный запуск не плодит дубли.
- Проверяет обязательные поля, категории и enum; выводит отчёт (`добавлено / обновлено / ошибок`).

## 7. `app/crud.py` и `app/search_utils.py` — общий слой логики и умный поиск
- Содержит `search_terms`, `get_term`, `list_categories`, `terms_by_category`, `random_term`, `create_feedback`, `get_stats`.
- Поиск работает без учёта регистра (`ilike`) по `term_kk`, `term_kk_latin`, `term_en`, `term_ru` и **`aliases`** (синонимы и русскоязычные написания англ. терминов: *фаервол, файрвол, брандмауэр, брандмауер, бэкап, озу, впн*).
- Дополнительно работает нормализация `э↔е`, `ё→е`, пробел/дефис и фонетический/нечёткий fallback (`difflib.SequenceMatcher`), если SQL `ilike` вернул 0 результатов (ловит опечатки вроде *файерволл*).
- **На защите:** «И сайт, и Telegram-бот вызывают одни и те же функции из `crud.py`, поэтому умный поиск и статистика единые».

## 8. `app/schemas.py` и `app/routers/` — API и сайт
- `api.py`: JSON-эндпоинты `/api/search`, `/api/categories`, `/api/random`, `/api/terms/{id}`, `/api/stats`.
- `feedback.py`: `POST /api/feedback` (запись оценки с `channel=web`).
- `pages.py`: Jinja2-страницы `/`, `/term/{id}`, `/category/{slug}`, `/about`, `/stats` полностью на казахском.
- **Доступность (Final, критерий 5):** `lang="kk"`, ссылка «Негізгі мазмұнға өту», `<label>` для поиска, `:focus-visible`, контрастные цвета, шрифт ≥ 16px, mobile-first вёрстка, безопасный DOM-рендер в `search.js` (без `innerHTML`).

## 9. `app/admin.py` — админка SQLAdmin (`/admin`)
- Защищена сессионной авторизацией (`AdminAuth`) с проверкой `ADMIN_USER`/`ADMIN_PASSWORD` через `hmac.compare_digest`.
- При создании или редактировании термина в `on_model_change` латиница пересчитывается автоматически.
- Таблицы `search_logs` и `feedbacks` доступны только для чтения (защита статистики от случайных правок).

## 10. `bot/handlers.py` и `app/main.py` — Telegram-бот (webhook + polling)
- Один FastAPI-сервис на Render принимает webhook от Telegram на `POST /tg/webhook` (отдельный платный worker не нужен).
- Защита webhook: проверка заголовка `X-Telegram-Bot-Api-Secret-Token` (при несовпадении возвращается 403).
- Команды: `/start`, `/help`, `/categories`, `/random` и поиск по любому тексту; HTML-экранирование через `html.escape()`.
- Локально можно тестировать без домена: `python -m bot.handlers --polling`.

## 11. `data/terms.csv` — черновик базы (300 терминов)
- 6 категорий по 50 терминов; добавлено поле `aliases` для русскоязычных написаний англ. терминов и аббревиатур. Распределение в черновике: `kirme` — 104, `kalka` — 91, `aralas` — 72, `tol` — 33.
- **Важно:** все 300 записей пока имеют статус `draft` — они не появятся на сайте, пока У1 не сверит их с `termincom.kz` и не переведёт в `verified`!
