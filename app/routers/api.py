"""JSON API KazTerm: поиск, карточки, категории, случайный термин, статистика."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.db import get_session
from app.models import Channel, Term
from app.schemas import CategoryOut, SourceOut, StatsOut, TermDetail, TermShort

router = APIRouter(prefix="/api", tags=["api"])


def _to_short(term: Term) -> TermShort:
    return TermShort(
        id=term.id,
        term_kk=term.term_kk,
        term_kk_latin=term.term_kk_latin,
        term_en=term.term_en,
        term_ru=term.term_ru,
        aliases=term.aliases,
        definition_kk=term.definition_kk,
        formation_type=term.formation_type,
        formation_label_kk=term.formation_label_kk,
        category_slug=term.category.slug,
        category_name_kk=term.category.name_kk,
    )


def _to_detail(term: Term) -> TermDetail:
    return TermDetail(
        id=term.id,
        term_kk=term.term_kk,
        term_kk_latin=term.term_kk_latin,
        term_en=term.term_en,
        term_ru=term.term_ru,
        aliases=term.aliases,
        definition_kk=term.definition_kk,
        example_kk=term.example_kk,
        formation_type=term.formation_type,
        formation_label_kk=term.formation_label_kk,
        status=term.status,
        audio_url=term.audio_url,
        category_slug=term.category.slug,
        category_name_kk=term.category.name_kk,
        source=(
            SourceOut(
                id=term.source.id, title=term.source.title, url=term.source.url
            )
            if term.source
            else None
        ),
        updated_at=term.updated_at,
    )


@router.get("/search", response_model=list[TermShort])
async def api_search(
    q: str = Query(default="", max_length=200),
    category: str | None = Query(default=None, max_length=64),
    session: AsyncSession = Depends(get_session),
):
    terms = await crud.search_terms(
        session, q=q, category_slug=category or None, limit=20, channel=Channel.web
    )
    return [_to_short(t) for t in terms]


@router.get("/categories", response_model=list[CategoryOut])
async def api_categories(session: AsyncSession = Depends(get_session)):
    cats = await crud.list_categories(session)
    return [CategoryOut(**c) for c in cats]


@router.get("/random", response_model=TermDetail)
async def api_random(session: AsyncSession = Depends(get_session)):
    term = await crud.random_term(session, daily=False)
    if term is None:
        raise HTTPException(status_code=404, detail="Тексерілген термин табылмады.")
    return _to_detail(term)


@router.get("/terms/{term_id}", response_model=TermDetail)
async def api_term(term_id: int, session: AsyncSession = Depends(get_session)):
    term = await crud.get_term(session, term_id=term_id, include_draft=False)
    if term is None:
        raise HTTPException(status_code=404, detail="Термин табылмады.")
    return _to_detail(term)


@router.get("/stats", response_model=StatsOut)
async def api_stats(session: AsyncSession = Depends(get_session)):
    data = await crud.get_stats(session)
    return StatsOut(**data)
