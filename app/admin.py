"""Админ-панель SQLAdmin на /admin для управления терминами, категориями и источниками."""

import hmac
import secrets
from typing import Any

from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlalchemy.ext.asyncio import AsyncEngine
from starlette.requests import Request

from app.config import settings
from app.models import Category, Feedback, SearchLog, Source, Term
from app.translit import to_latin


class AdminAuth(AuthenticationBackend):
    """Простая сессионная авторизация по ADMIN_USER и ADMIN_PASSWORD из .env."""

    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = str(form.get("username", ""))
        password = str(form.get("password", ""))
        user_ok = hmac.compare_digest(username, settings.admin_user)
        pass_ok = hmac.compare_digest(password, settings.admin_password)
        if user_ok and pass_ok:
            # Сохраняем случайный токен сессии; само значение проверяется при запросах.
            token = secrets.token_urlsafe(32)
            request.session.update({"token": token})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return bool(request.session.get("token"))


class TermAdmin(ModelView, model=Term):
    name = "Термин"
    name_plural = "Терминдер"
    icon = "fa-solid fa-book"

    column_list = [
        Term.id,
        Term.term_kk,
        Term.term_kk_latin,
        Term.term_en,
        Term.term_ru,
        Term.category,
        Term.formation_type,
        Term.status,
        Term.updated_at,
    ]
    column_searchable_list = [
        Term.term_kk,
        Term.term_kk_latin,
        Term.term_en,
        Term.term_ru,
        Term.aliases,
    ]
    column_filters = [Term.category, Term.status, Term.formation_type]
    form_excluded_columns = [Term.feedbacks, Term.created_at, Term.updated_at]
    column_default_sort = [(Term.id, True)]
    page_size = 25

    async def on_model_change(
        self,
        data: dict,
        model: Any,
        is_created: bool,
        request: Request,
        session: Any = None,
    ) -> None:
        # Автоматически пересчитываем латиницу при каждом создании/редактировании термина.
        raw_kk = str(data.get("term_kk") or getattr(model, "term_kk", "") or "")
        latin = to_latin(raw_kk)
        data["term_kk_latin"] = latin
        model.term_kk_latin = latin


class CategoryAdmin(ModelView, model=Category):
    name = "Санат"
    name_plural = "Санаттар"
    icon = "fa-solid fa-folder"

    column_list = [Category.id, Category.slug, Category.name_kk, Category.name_ru, Category.name_en]
    column_searchable_list = [Category.slug, Category.name_kk, Category.name_ru, Category.name_en]
    form_excluded_columns = [Category.terms]


class SourceAdmin(ModelView, model=Source):
    name = "Дереккөз"
    name_plural = "Дереккөздер"
    icon = "fa-solid fa-link"

    column_list = [Source.id, Source.title, Source.url]
    column_searchable_list = [Source.title, Source.url]
    form_excluded_columns = [Source.terms]


class SearchLogAdmin(ModelView, model=SearchLog):
    name = "Іздеу журналы"
    name_plural = "Іздеу журналы"
    icon = "fa-solid fa-magnifying-glass"

    can_create = False
    can_edit = False
    can_delete = False
    column_list = [SearchLog.id, SearchLog.query, SearchLog.found, SearchLog.channel, SearchLog.created_at]
    column_searchable_list = [SearchLog.query]
    column_filters = [SearchLog.found, SearchLog.channel]
    column_default_sort = [(SearchLog.created_at, True)]


class FeedbackAdmin(ModelView, model=Feedback):
    name = "Пікір"
    name_plural = "Пікірлер"
    icon = "fa-solid fa-thumbs-up"

    can_create = False
    can_edit = False
    can_delete = False
    column_list = [Feedback.id, Feedback.term, Feedback.useful, Feedback.channel, Feedback.comment, Feedback.created_at]
    column_filters = [Feedback.useful, Feedback.channel]
    column_default_sort = [(Feedback.created_at, True)]


def setup_admin(app: Any, engine: AsyncEngine) -> Admin:
    """Подключает защищённую админ-панель SQLAdmin к приложению FastAPI."""
    auth_backend = AdminAuth(secret_key=settings.secret_key)
    admin = Admin(
        app=app,
        engine=engine,
        base_url="/admin",
        title=f"{settings.app_name} Admin",
        authentication_backend=auth_backend,
    )
    admin.add_view(TermAdmin)
    admin.add_view(CategoryAdmin)
    admin.add_view(SourceAdmin)
    admin.add_view(SearchLogAdmin)
    admin.add_view(FeedbackAdmin)
    return admin
