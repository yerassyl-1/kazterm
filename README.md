# KazTerm — Қазақ тіліндегі цифрлық терминдер дерекқоры

Учебный научно-прикладной проект по курсу **KL2203 «Қазақ тілі» (B2-1)**, Astana IT University.
Тема: *«Қазақ тіліндегі цифрлық терминдерді жүйелеу және дерекқор жасау»*.

Один сервис (**FastAPI + PostgreSQL**) объединяет **веб-сайт** (Jinja2), **JSON API**, **админ-панель** (`/admin`, SQLAdmin) и **Telegram-бота** (**aiogram 3**, webhook).

## Локальный запуск (Windows PowerShell)

```powershell
cd C:\Users\era\.gemini\antigravity\scratch\kazterm
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python scripts\import_terms.py data\terms.csv
.\.venv\Scripts\uvicorn app.main:app --reload
```

- Сайт: `http://127.0.0.1:8000/`
- Админка: `http://127.0.0.1:8000/admin` (логин и пароль из `.env`)
- API-документация (Swagger): `http://127.0.0.1:8000/docs`
- Проверка здоровья: `http://127.0.0.1:8000/health`

> Примечание: в черновике `data/terms.csv` все 120 терминов имеют статус `draft`, поэтому на сайте отобразится 0 терминов, пока У1 не сверит их с `termincom.kz` и не поменяет статус на `verified` (в CSV или в `/admin`).

## Локальный запуск Telegram-бота (polling)

```powershell
# Укажите BOT_TOKEN в .env, затем:
.\.venv\Scripts\python -m bot.handlers --polling
```

## Запуск тестов

```powershell
.\.venv\Scripts\pytest -q
```

---

## Deploy: GitHub → Neon PostgreSQL → BotFather → Render

> **Важно:** аккаунты, токены и пароли создавайте и вводите сами. Файл `.env` никогда не отправляйте в GitHub (он уже в `.gitignore`).

### Шаг 1. Репозиторий на GitHub
1. Создайте новый репозиторий на GitHub (например, `kazterm`).
2. Из папки `C:\Users\era\.gemini\antigravity\scratch\kazterm` загрузите код:
   ```powershell
   git init
   git add .
   git status   # убедитесь, что .env и dev.db НЕ попали в список!
   git commit -m "Initial KazTerm release"
   git branch -M main
   git remote add origin https://github.com/<ВАШ_ЛОГИН>/kazterm.git
   git push -u origin main
   ```

### Шаг 2. Облачная база PostgreSQL на Neon
1. Зарегистрируйтесь на https://neon.tech и создайте бесплатный проект (`kazterm`).
2. Нажмите **Connect** и скопируйте строку подключения вида:
   `postgresql://USER:PASSWORD@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require`
   *(Код в `app/db.py` сам заменит схему на `postgresql+asyncpg://` и настроит `ssl="require"`.)*

### Шаг 3. Telegram-бот через @BotFather
1. Откройте `@BotFather` в Telegram → `/newbot` → задайте имя и username (напр., `kazterm_bot`).
2. Скопируйте выданный `BOT_TOKEN`.

### Шаг 4. Деплой на Render (1 бесплатный Web Service)
1. Зарегистрируйтесь на https://render.com → **New** → **Web Service** → подключите репозиторий `kazterm`.
2. Укажите параметры:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Instance Type:** Free
3. В разделе **Environment Variables** добавьте все переменные из `.env.example`:
   - `APP_NAME` = `KazTerm`
   - `DATABASE_URL` = строка подключения из Neon
   - `BOT_TOKEN` = токен из `@BotFather`
   - `BASE_URL` = URL вашего сервиса на Render (например, `https://kazterm.onrender.com`; можно добавить сразу после первого деплоя и нажать *Manual Deploy*)
   - `WEBHOOK_SECRET` = длинная случайная строка (буквы, цифры, дефис)
   - `ADMIN_USER` = логин админа
   - `ADMIN_PASSWORD` = надёжный пароль
   - `SECRET_KEY` = длинная случайная строка для подписи сессий
4. Нажмите **Deploy Web Service**. При старте автоматически применятся миграции и зарегистрируется webhook бота (`/tg/webhook`).

### Шаг 5. Импорт проверенных терминов в Neon
После того как **У1** сверит термины с `termincom.kz` и проставит `status=verified` в `data/terms.csv`:
```powershell
$env:DATABASE_URL="postgresql://USER:PASSWORD@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require"
.\.venv\Scripts\python scripts\import_terms.py data\terms.csv
```

### Шаг 6. Проверка после деплоя
- `https://<ваш-сервис>.onrender.com/health` → `{"status":"ok","app":"KazTerm"}`
- `https://<ваш-сервис>.onrender.com/` → сайт открывается, поиск на KZ/RU/EN работает
- `https://<ваш-сервис>.onrender.com/admin` → вход по `ADMIN_USER`/`ADMIN_PASSWORD` работает
- В Telegram: отправить `/start` и слово `шолғыш` боту — приходит карточка

### Предупреждение перед защитой!
- Бесплатный сервис **Render засыпает** после 15 минут без запросов: первое открытие занимает **~50 секунд**.
- Бесплатный проект **Supabase** (если выберете его вместо Neon) ставится на паузу после 7 дней без активности.
- **За 5 минут до защиты** обязательно откройте сайт и `/stats`, чтобы «разбудить» сервер и БД. Держите наготове **локальный запуск** и **короткое демо-видео** на случай перебоев с интернетом.

## Пояснения к коду для защиты

См. [docs/EXPLAIN.md](docs/EXPLAIN.md).
