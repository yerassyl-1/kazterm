"""Настройки приложения KazTerm из переменных окружения (.env)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Читаем значения из файла .env в корне проекта (секреты не храним в коде).
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "KazTerm"
    database_url: str = "sqlite+aiosqlite:///./dev.db"

    # Настройки Telegram-бота (необязательны для локального запуска только сайта).
    bot_token: str = ""
    base_url: str = ""
    webhook_secret: str = "dev-webhook-secret"

    # Учётные данные администратора для входа в /admin (задаются в .env).
    admin_user: str = "admin"
    admin_password: str = "change-me"
    secret_key: str = "dev-secret-key-change-in-production"


settings = Settings()
