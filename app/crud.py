"""Общие операции с базой данных (CRUD) — используются и сайтом, и Telegram-ботом."""

from datetime import date

from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    FORMATION_LABELS_KK,
    Category,
    Channel,
    Feedback,
    FormationType,
    SearchLog,
    Term,
    TermStatus,
)
from app.search_utils import fuzzy_score, query_variants


def _term_options():
    """Жадно подгружает category и source, чтобы не было лишних запросов в async."""
    return (selectinload(Term.category), selectinload(Term.source))


async def search_terms(
    session: AsyncSession,
    q: str,
    category_slug: str | None = None,
    limit: int = 20,
    channel: Channel = Channel.web,
    log: bool = True,
) -> list[Term]:
    """Ищет проверенные термины по KZ, латинице, EN, RU и aliases с записью в SearchLog.

    1) Сначала выполняется быстрый SQL ILIKE-поиск с вариантами э↔е, ё→е, пробел/дефис.
    2) Если ничего не найдено и запрос >= 3 символов, включается нечёткий/фонетический поиск
       (находит «файерволл», «бэкапп» и другие кириллические варианты англ. терминов).
    """
    query_text = (q or "").strip()
    if not query_text and not category_slug:
        return []

    stmt = (
        select(Term)
        .join(Category, Term.category_id == Category.id)
        .options(*_term_options())
        .where(Term.status == TermStatus.verified)
    )

    if category_slug:
        stmt = stmt.where(Category.slug == category_slug)

    if query_text:
        variants = query_variants(query_text)
        like_clauses = []
        exact_clauses = []
        prefix_clauses = []

        for v in variants:
            pattern = f"%{v}%"
            prefix = f"{v}%"
            v_low = v.lower()
            like_clauses.extend(
                [
                    Term.term_kk.ilike(pattern),
                    Term.term_kk_latin.ilike(pattern),
                    Term.term_en.ilike(pattern),
                    Term.term_ru.ilike(pattern),
                    Term.aliases.ilike(pattern),
                ]
            )
            exact_clauses.extend(
                [
                    func.lower(Term.term_kk) == v_low,
                    func.lower(Term.term_kk_latin) == v_low,
                    func.lower(Term.term_en) == v_low,
                    func.lower(Term.term_ru) == v_low,
                    func.lower(Term.aliases) == v_low,
                ]
            )
            prefix_clauses.extend(
                [
                    Term.term_kk.ilike(prefix),
                    Term.term_kk_latin.ilike(prefix),
                    Term.term_en.ilike(prefix),
                    Term.term_ru.ilike(prefix),
                    Term.aliases.ilike(prefix),
                ]
            )

        stmt = stmt.where(or_(*like_clauses))
        rank = case(
            (or_(*exact_clauses), 0),
            (or_(*prefix_clauses), 1),
            else_=2,
        )
        stmt = stmt.order_by(rank, Term.term_kk)
    else:
        stmt = stmt.order_by(Term.term_kk)

    stmt = stmt.limit(limit)
    result = await session.execute(stmt)
    terms = list(result.scalars().all())

    # Фонетический / нечёткий fallback при 0 точных/подстрочных совпадениях.
    if not terms and len(query_text) >= 3:
        fb_stmt = (
            select(Term)
            .join(Category, Term.category_id == Category.id)
            .options(*_term_options())
            .where(Term.status == TermStatus.verified)
        )
        if category_slug:
            fb_stmt = fb_stmt.where(Category.slug == category_slug)
        candidates = list((await session.execute(fb_stmt)).scalars().all())
        scored = [
            (fuzzy_score(query_text, t), t)
            for t in candidates
        ]
        scored = [(sc, t) for sc, t in scored if sc >= 0.72]
        scored.sort(key=lambda pair: (-pair[0], pair[1].term_kk))
        terms = [t for _, t in scored[:limit]]

    if log and query_text:
        session.add(
            SearchLog(
                query=query_text[:200],
                found=len(terms) > 0,
                channel=channel,
            )
        )
        await session.commit()

    return terms


async def get_term(
    session: AsyncSession, term_id: int, include_draft: bool = False
) -> Term | None:
    """Возвращает карточку термина по ID (по умолчанию только verified)."""
    stmt = select(Term).options(*_term_options()).where(Term.id == term_id)
    if not include_draft:
        stmt = stmt.where(Term.status == TermStatus.verified)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_categories(session: AsyncSession) -> list[dict]:
    """Возвращает все категории и количество проверенных терминов в каждой."""
    count_expr = func.count(
        case((Term.status == TermStatus.verified, Term.id))
    ).label("term_count")

    stmt = (
        select(Category, count_expr)
        .outerjoin(Term, Term.category_id == Category.id)
        .group_by(Category.id)
        .order_by(Category.id)
    )
    rows = (await session.execute(stmt)).all()
    return [
        {
            "id": cat.id,
            "slug": cat.slug,
            "name_kk": cat.name_kk,
            "name_ru": cat.name_ru,
            "name_en": cat.name_en,
            "term_count": int(cnt or 0),
        }
        for cat, cnt in rows
    ]


async def get_category_by_slug(session: AsyncSession, slug: str) -> Category | None:
    result = await session.execute(select(Category).where(Category.slug == slug))
    return result.scalar_one_or_none()


async def terms_by_category(
    session: AsyncSession, slug: str, limit: int = 200
) -> list[Term]:
    """Список проверенных терминов выбранной категории."""
    stmt = (
        select(Term)
        .join(Category, Term.category_id == Category.id)
        .options(*_term_options())
        .where(Category.slug == slug, Term.status == TermStatus.verified)
        .order_by(Term.term_kk)
        .limit(limit)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def random_term(session: AsyncSession, daily: bool = False) -> Term | None:
    """Возвращает случайный проверенный термин (или детерминированный «термин дня»)."""
    if daily:
        total = await session.scalar(
            select(func.count(Term.id)).where(Term.status == TermStatus.verified)
        )
        if not total:
            return None
        offset = date.today().toordinal() % total
        stmt = (
            select(Term)
            .options(*_term_options())
            .where(Term.status == TermStatus.verified)
            .order_by(Term.id)
            .offset(offset)
            .limit(1)
        )
        return (await session.execute(stmt)).scalar_one_or_none()

    stmt = (
        select(Term)
        .options(*_term_options())
        .where(Term.status == TermStatus.verified)
        .order_by(func.random())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def create_feedback(
    session: AsyncSession,
    term_id: int,
    useful: bool,
    channel: Channel = Channel.web,
    comment: str | None = None,
) -> Feedback | None:
    """Сохраняет оценку карточки. Возвращает None, если проверенный термин не найден."""
    term = await get_term(session, term_id, include_draft=False)
    if term is None:
        return None
    fb = Feedback(
        term_id=term_id,
        useful=useful,
        channel=channel,
        comment=(comment or "").strip() or None,
    )
    session.add(fb)
    await session.commit()
    await session.refresh(fb)
    return fb


async def get_stats(session: AsyncSession) -> dict:
    """Сводная статистика базы, поисков и оценок (для главы 2 и защиты Final)."""
    total_verified = int(
        await session.scalar(
            select(func.count(Term.id)).where(Term.status == TermStatus.verified)
        )
        or 0
    )
    total_draft = int(
        await session.scalar(
            select(func.count(Term.id)).where(Term.status == TermStatus.draft)
        )
        or 0
    )

    cats = await list_categories(session)
    by_category = [
        {"slug": c["slug"], "name_kk": c["name_kk"], "count": c["term_count"]}
        for c in cats
    ]

    form_stmt = (
        select(Term.formation_type, func.count(Term.id))
        .where(Term.status == TermStatus.verified)
        .group_by(Term.formation_type)
    )
    form_counts = dict((await session.execute(form_stmt)).all())
    by_formation = [
        {
            "formation_type": ft.value,
            "label_kk": FORMATION_LABELS_KK[ft],
            "count": int(form_counts.get(ft, 0)),
        }
        for ft in FormationType
    ]

    total_searches = int(
        await session.scalar(select(func.count(SearchLog.id))) or 0
    )
    found_searches = int(
        await session.scalar(
            select(func.count(SearchLog.id)).where(SearchLog.found.is_(True))
        )
        or 0
    )
    found_rate = (
        round((found_searches / total_searches) * 100, 1) if total_searches else 0.0
    )

    ch_stmt = select(SearchLog.channel, func.count(SearchLog.id)).group_by(
        SearchLog.channel
    )
    ch_rows = dict((await session.execute(ch_stmt)).all())
    searches_by_channel = {
        "web": int(ch_rows.get(Channel.web, 0)),
        "bot": int(ch_rows.get(Channel.bot, 0)),
    }

    total_feedback = int(await session.scalar(select(func.count(Feedback.id))) or 0)
    useful_feedback = int(
        await session.scalar(
            select(func.count(Feedback.id)).where(Feedback.useful.is_(True))
        )
        or 0
    )
    useful_rate = (
        round((useful_feedback / total_feedback) * 100, 1) if total_feedback else 0.0
    )

    return {
        "total_verified": total_verified,
        "total_draft": total_draft,
        "by_category": by_category,
        "by_formation": by_formation,
        "total_searches": total_searches,
        "found_searches": found_searches,
        "found_rate": found_rate,
        "searches_by_channel": searches_by_channel,
        "total_feedback": total_feedback,
        "useful_feedback": useful_feedback,
        "useful_rate": useful_rate,
    }
