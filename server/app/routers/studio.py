"""YouTube/Shorts Studio endpoints for title, description, and tag generation."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.users import current_active_user
from ..core.db import get_async_session
from ..models.job import ClipJob
from ..models.user import User, UserApiKeys
from ..schemas.job import StudioTitlesRequest, StudioTitlesResponse
from ..services.ai_service import generate_studio_titles

router = APIRouter(prefix="/api/studio", tags=["studio"])


@router.post("/titles", response_model=StudioTitlesResponse)
async def create_studio_titles(
    payload: StudioTitlesRequest,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> StudioTitlesResponse:
    """Generate Shorts titles, description, and tags from a job or custom topic."""
    topic = (payload.topic or "").strip()
    transcript_excerpt = ""

    if payload.job_id:
        job = await session.get(ClipJob, payload.job_id)
        if job is None or job.user_id != user.id:
            raise HTTPException(status_code=404, detail="Job not found.")
        if not topic:
            topic = job.title
        transcript_data = json.loads(job.transcript_json or "{}")
        transcript_excerpt = str(transcript_data.get("text", ""))

    keys_row = (
        await session.execute(select(UserApiKeys).where(UserApiKeys.user_id == user.id))
    ).scalar_one_or_none()

    titles, description, tags, source = await generate_studio_titles(
        topic=topic or "Creator Highlight Clip",
        transcript_excerpt=transcript_excerpt,
        tone=payload.tone,
        gemini_api_key=keys_row.gemini_api_key if keys_row else None,
    )
    return StudioTitlesResponse(
        titles=titles,
        description=description,
        tags=tags,
        source=source,  # type: ignore[arg-type]
    )
