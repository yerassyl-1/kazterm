"""Маршрут обратной связи пользователей: POST /api/feedback."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app import crud
from app.db import get_session
from app.models import Channel
from app.schemas import FeedbackIn, FeedbackOut

router = APIRouter(prefix="/api", tags=["feedback"])


@router.post("/feedback", response_model=FeedbackOut, status_code=201)
async def post_feedback(
    payload: FeedbackIn,
    session: AsyncSession = Depends(get_session),
):
    fb = await crud.create_feedback(
        session,
        term_id=payload.term_id,
        useful=payload.useful,
        channel=Channel.web,
        comment=payload.comment,
    )
    if fb is None:
        raise HTTPException(status_code=404, detail="Термин табылмады.")
    return FeedbackOut(
        id=fb.id,
        term_id=fb.term_id,
        useful=fb.useful,
        channel=fb.channel,
        created_at=fb.created_at,
    )
