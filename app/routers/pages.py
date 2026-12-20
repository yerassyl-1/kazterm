"""HTML-страницы сайта KazTerm (Jinja2, интерфейс на казахском языке)."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.config import settings
from app.db import get_session
from app.models import Channel

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(tags=["pages"])


def _ctx(request: Request, **extra) -> dict:
    return {"request": request, "app_name": settings.app_name, **extra}


@router.get("/", response_class=HTMLResponse)
async def home_page(
    request: Request,
    q: str = Query(default="", max_length=200),
    session: AsyncSession = Depends(get_session),
):
    categories = await crud.list_categories(session)
    daily_term = await crud.random_term(session, daily=True)
    stats = await crud.get_stats(session)
    initial_results = (
        await crud.search_terms(session, q=q, limit=20, channel=Channel.web)
        if q.strip()
        else []
    )
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context=_ctx(
            request,
            categories=categories,
            daily_term=daily_term,
            total_verified=stats["total_verified"],
            q=q,
            initial_results=initial_results,
        ),
    )


@router.get("/term/{term_id}", response_class=HTMLResponse)
async def term_page(
    request: Request,
    term_id: int,
    session: AsyncSession = Depends(get_session),
):
    term = await crud.get_term(session, term_id=term_id, include_draft=False)
    if term is None:
        raise HTTPException(status_code=404, detail="Термин табылмады.")
    return templates.TemplateResponse(
        request=request,
        name="term.html",
        context=_ctx(request, term=term),
    )


@router.get("/category/{slug}", response_class=HTMLResponse)
async def category_page(
    request: Request,
    slug: str,
    session: AsyncSession = Depends(get_session),
):
    category = await crud.get_category_by_slug(session, slug)
    if category is None:
        raise HTTPException(status_code=404, detail="Санат табылмады.")
    terms = await crud.terms_by_category(session, slug)
    return templates.TemplateResponse(
        request=request,
        name="category.html",
        context=_ctx(request, category=category, terms=terms),
    )


@router.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context=_ctx(request),
    )


@router.get("/stats", response_class=HTMLResponse)
async def stats_page(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    stats = await crud.get_stats(session)
    return templates.TemplateResponse(
        request=request,
        name="stats.html",
        context=_ctx(request, stats=stats),
    )
