"""Pydantic-схемы для JSON API KazTerm."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models import Channel, FormationType, TermStatus


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name_kk: str
    name_ru: str
    name_en: str
    term_count: int = 0


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    url: str | None = None


class TermShort(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    term_kk: str
    term_kk_latin: str
    term_en: str
    term_ru: str
    aliases: str | None = None
    definition_kk: str
    formation_type: FormationType
    formation_label_kk: str
    category_slug: str
    category_name_kk: str


class TermDetail(TermShort):
    example_kk: str
    status: TermStatus
    audio_url: str | None = None
    source: SourceOut | None = None
    updated_at: datetime


class FeedbackIn(BaseModel):
    term_id: int
    useful: bool
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    id: int
    term_id: int
    useful: bool
    channel: Channel
    created_at: datetime


class FormationStat(BaseModel):
    formation_type: str
    label_kk: str
    count: int


class CategoryStat(BaseModel):
    slug: str
    name_kk: str
    count: int


class StatsOut(BaseModel):
    total_verified: int
    total_draft: int
    by_category: list[CategoryStat]
    by_formation: list[FormationStat]
    total_searches: int
    found_searches: int
    found_rate: float
    searches_by_channel: dict[str, int]
    total_feedback: int
    useful_feedback: int
    useful_rate: float
