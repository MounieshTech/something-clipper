"""Per-clip inspector and FFmpeg editor endpoints (transcript, scenes, EDL, trim, reframe, subtitles, hook)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.users import current_active_user
from ..core.db import get_async_session
from ..models.user import User
from ..schemas.job import (
    ClipRead,
    EdlResponse,
    HookRequest,
    ReframeRequest,
    RerenderRequest,
    ScenesResponse,
    SubtitleRequest,
    TranscriptResponse,
    TranscriptWord,
)
from ..services.pipeline import get_clip_and_job, rerender_clip_file
from .jobs import _serialize_clip

router = APIRouter(prefix="/api/clips", tags=["clips"])


@router.get("/{job_id}/{clip_index}/transcript", response_model=TranscriptResponse)
async def get_clip_transcript(
    job_id: str,
    clip_index: int,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> TranscriptResponse:
    """Return word-timed transcript filtered to the clip's time range."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    payload = json.loads(job.transcript_json or '{"text": "", "words": []}')
    words = [
        TranscriptWord(**w)
        for w in payload.get("words", [])
        if float(w["end"]) >= clip.start_seconds and float(w["start"]) <= clip.end_seconds
    ]
    text = " ".join(w.word for w in words).strip() or payload.get("text", "")
    return TranscriptResponse(job_id=job_id, clip_index=clip_index, text=text, words=words)


@router.get("/{job_id}/{clip_index}/scenes", response_model=ScenesResponse)
async def get_clip_scenes(
    job_id: str,
    clip_index: int,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ScenesResponse:
    """Return detected shot boundary timestamps within the clip window."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    all_scenes = [float(s) for s in json.loads(job.scenes_json or "[]")]
    in_range = [round(s - clip.start_seconds, 2) for s in all_scenes if clip.start_seconds <= s <= clip.end_seconds]
    return ScenesResponse(job_id=job_id, clip_index=clip_index, scenes=in_range)


@router.get("/{job_id}/{clip_index}/edl", response_model=EdlResponse)
async def get_clip_edl(
    job_id: str,
    clip_index: int,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> EdlResponse:
    """Return the current Edit Decision List state for a clip."""
    try:
        _, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return EdlResponse(
        job_id=job_id,
        clip_index=clip_index,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        aspect_ratio=clip.aspect_ratio,  # type: ignore[arg-type]
        framing_mode=clip.framing_mode,  # type: ignore[arg-type]
        crop_x_ratio=clip.crop_x_ratio,
        has_subtitles=clip.has_subtitles,
        subtitle_style=clip.subtitle_style,  # type: ignore[arg-type]
        hook_text=clip.hook_text,
        version=clip.version,
    )


@router.post("/{job_id}/{clip_index}/rerender", response_model=ClipRead)
async def rerender_clip_trim(
    job_id: str,
    clip_index: int,
    payload: RerenderRequest,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ClipRead:
    """Update start/end timestamps and re-render the clip with FFmpeg."""
    if payload.end_seconds <= payload.start_seconds:
        raise HTTPException(status_code=400, detail="end_seconds must be greater than start_seconds.")

    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    max_dur = job.source_duration or payload.end_seconds
    clip.start_seconds = round(min(payload.start_seconds, max(0.0, max_dur - 1.0)), 2)
    clip.end_seconds = round(min(payload.end_seconds, max_dur), 2)
    clip.duration_seconds = round(max(0.5, clip.end_seconds - clip.start_seconds), 2)
    clip.version += 1

    rerender_clip_file(job, clip)
    await session.commit()
    await session.refresh(clip)
    return _serialize_clip(clip)


@router.post("/{job_id}/{clip_index}/reframe", response_model=ClipRead)
async def reframe_clip(
    job_id: str,
    clip_index: int,
    payload: ReframeRequest,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ClipRead:
    """Change aspect ratio, framing mode, or horizontal crop offset and re-render."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    clip.aspect_ratio = payload.aspect_ratio
    clip.framing_mode = payload.framing_mode
    clip.crop_x_ratio = payload.crop_x_ratio
    clip.version += 1

    rerender_clip_file(job, clip)
    await session.commit()
    await session.refresh(clip)
    return _serialize_clip(clip)


@router.post("/{job_id}/{clip_index}/subtitle", response_model=ClipRead)
async def apply_subtitle(
    job_id: str,
    clip_index: int,
    payload: SubtitleRequest,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ClipRead:
    """Burn styled ASS subtitles into the clip and re-render."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if payload.text_override:
        tokens = payload.text_override.split()
        step = max(0.25, clip.duration_seconds / max(1, len(tokens)))
        words = [
            {
                "word": tok,
                "start": round(clip.start_seconds + i * step, 2),
                "end": round(clip.start_seconds + (i + 1) * step, 2),
            }
            for i, tok in enumerate(tokens)
        ]
        existing = json.loads(job.transcript_json or '{"text": "", "words": []}')
        existing["words"] = words
        existing["text"] = payload.text_override
        job.transcript_json = json.dumps(existing)

    clip.has_subtitles = True
    clip.subtitle_style = payload.style
    clip.version += 1

    rerender_clip_file(job, clip)
    await session.commit()
    await session.refresh(clip)
    return _serialize_clip(clip)


@router.delete("/{job_id}/{clip_index}/subtitle", response_model=ClipRead)
async def remove_subtitle(
    job_id: str,
    clip_index: int,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ClipRead:
    """Remove burned-in subtitles by re-rendering from the clean source."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    clip.has_subtitles = False
    clip.version += 1

    rerender_clip_file(job, clip)
    await session.commit()
    await session.refresh(clip)
    return _serialize_clip(clip)


@router.post("/{job_id}/{clip_index}/hook", response_model=ClipRead)
async def apply_hook(
    job_id: str,
    clip_index: int,
    payload: HookRequest,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> ClipRead:
    """Burn a top hook headline banner onto the clip."""
    try:
        job, clip = await get_clip_and_job(session, job_id, clip_index, user.id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    clip.hook_text = payload.hook_text.strip()
    clip.version += 1

    rerender_clip_file(job, clip)
    await session.commit()
    await session.refresh(clip)
    return _serialize_clip(clip)
