"""Модели реляционной базы данных KazTerm (SQLAlchemy 2.0)."""

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Текущее время в UTC (для меток created_at и updated_at)."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Базовый класс для всех таблиц проекта."""


class FormationType(str, enum.Enum):
    """Способ образования термина (основа научной систематизации)."""

    kirme = "kirme"      # Заимствованное слово
    kalka = "kalka"      # Калька (пословный перевод)
    tol = "tol"          # Исконно казахское слово / семантическое переосмысление
    aralas = "aralas"    # Смешанное (гибрид)


class TermStatus(str, enum.Enum):
    """Статус проверки термина: на сайт попадают только verified."""

    draft = "draft"
    verified = "verified"


class Channel(str, enum.Enum):
    """Канал обращения пользователя (для статистики тестирования)."""

    web = "web"
    bot = "bot"


# Подписи на казахском языке для отображения в интерфейсе и боте.
FORMATION_LABELS_KK: dict[FormationType, str] = {
    FormationType.kirme: "Кірме сөз",
    FormationType.kalka: "Калька",
    FormationType.tol: "Төл сөз",
    FormationType.aralas: "Аралас",
}


class Category(Base):
    """Тематическая категория терминов (6 категорий в базе)."""

    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name_kk: Mapped[str] = mapped_column(String(120))
    name_ru: Mapped[str] = mapped_column(String(120))
    name_en: Mapped[str] = mapped_column(String(120))

    terms: Mapped[list["Term"]] = relationship(back_populates="category")

    def __str__(self) -> str:
        return self.name_kk


class Source(Base):
    """Источник подтверждения термина (termincom.kz, словарь, учебник)."""

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(255), unique=True)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    terms: Mapped[list["Term"]] = relationship(back_populates="source")

    def __str__(self) -> str:
        return self.title


class Term(Base):
    """Основная таблица: карточка цифрового термина."""

    __tablename__ = "terms"
    __table_args__ = (
        UniqueConstraint("term_kk", "term_en", name="uq_term_kk_en"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term_kk: Mapped[str] = mapped_column(String(160), index=True)
    term_kk_latin: Mapped[str] = mapped_column(String(180), index=True, default="")
    term_en: Mapped[str] = mapped_column(String(160), index=True)
    term_ru: Mapped[str] = mapped_column(String(160), index=True)
    # Синонимы, аббревиатуры и популярные русскоязычные написания англ. терминов (через запятую).
    aliases: Mapped[str | None] = mapped_column(Text, nullable=True)
    definition_kk: Mapped[str] = mapped_column(Text)
    example_kk: Mapped[str] = mapped_column(Text)
    formation_type: Mapped[FormationType] = mapped_column(
        SAEnum(FormationType, name="formation_type_enum")
    )
    status: Mapped[TermStatus] = mapped_column(
        SAEnum(TermStatus, name="term_status_enum"),
        default=TermStatus.draft,
        index=True,
    )
    audio_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    category: Mapped["Category"] = relationship(back_populates="terms")
    source: Mapped["Source | None"] = relationship(back_populates="terms")
    feedbacks: Mapped[list["Feedback"]] = relationship(
        back_populates="term", cascade="all, delete-orphan"
    )

    @property
    def formation_label_kk(self) -> str:
        return FORMATION_LABELS_KK.get(self.formation_type, str(self.formation_type))

    def __str__(self) -> str:
        return f"{self.term_kk} ({self.term_en})"


class SearchLog(Base):
    """Журнал поисковых запросов (нужен для реальных метрик тестирования)."""

    __tablename__ = "search_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    query: Mapped[str] = mapped_column(String(200), index=True)
    found: Mapped[bool] = mapped_column(Boolean, default=False)
    channel: Mapped[Channel] = mapped_column(SAEnum(Channel, name="channel_enum"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class Feedback(Base):
    """Оценка карточки термина пользователями («Пайдалы ма? 👍/👎»)."""

    __tablename__ = "feedbacks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    term_id: Mapped[int] = mapped_column(ForeignKey("terms.id"), index=True)
    useful: Mapped[bool] = mapped_column(Boolean)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    channel: Mapped[Channel] = mapped_column(
        SAEnum(Channel, name="channel_enum"), default=Channel.web
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    term: Mapped["Term"] = relationship(back_populates="feedbacks")
