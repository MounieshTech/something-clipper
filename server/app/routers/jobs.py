"""Clipping jobs, project history, ZIP export, and media streaming endpoints."""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.users import current_active_user
from ..core.config import settings
from ..core.db import get_async_session
from ..models.job import ClipJob, ClipRecord
from ..models.user import User
from ..schemas.job import (
    AspectRatio,
    ClipRead,
    EstimateRequest,
    EstimateResponse,
    JobRead,
    UrlJobRequest,
)
from ..services.ffmpeg_service import build_zip_archive, probe_url_duration
from ..services.pipeline import run_job_pipeline

router = APIRouter(prefix="/api", tags=["jobs"])


def _serialize_clip(clip: ClipRecord) -> ClipRead:
    return ClipRead(
        index=clip.index,
        title=clip.title,
        hook_text=clip.hook_text,
        virality_score=clip.virality_score,
        filename=clip.filename,
        url=f"/api/media/{clip.job_id}/{clip.filename}?v={clip.version}",
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        duration_seconds=clip.duration_seconds,
        aspect_ratio=clip.aspect_ratio,  # type: ignore[arg-type]
        framing_mode=clip.framing_mode,  # type: ignore[arg-type]
        crop_x_ratio=clip.crop_x_ratio,
        has_subtitles=clip.has_subtitles,
        subtitle_style=clip.subtitle_style,  # type: ignore[arg-type]
        version=clip.version,
    )


def serialize_job(job: ClipJob) -> JobRead:
    return JobRead(
        job_id=job.id,
        title=job.title,
        source_type=job.source_type,
        source_filename=job.source_filename,
        source_url=job.source_url,
        source_duration=job.source_duration,
        aspect_ratio=job.aspect_ratio,  # type: ignore[arg-type]
        clip_duration=job.clip_duration,
        clip_count=job.clip_count,
        status=job.status,  # type: ignore[arg-type]
        stage=job.stage,
        progress=job.progress,
        error=job.error,
        created_at=job.created_at,
        clips=[_serialize_clip(c) for c in job.clips],
    )


@router.post("/process/estimate", response_model=EstimateResponse)
async def estimate_process(
    payload: EstimateRequest,
    _: User = Depends(current_active_user),
) -> EstimateResponse:
    """Estimate clip count from local video seconds or remote URL metadata."""
    dur = payload.seconds
    if dur is None and payload.url:
        dur = probe_url_duration(payload.url.strip())

    if dur and dur > 0:
        est_clips = min(payload.clip_count, max(1, int(dur // max(5, payload.clip_duration * 0.5))))
        return EstimateResponse(
            source_duration=round(dur, 2),
            estimated_clips=est_clips,
            note=f"Estimated {est_clips} clip(s) from ~{round(dur)}s source video.",
        )

    return EstimateResponse(
        source_duration=None,
        estimated_clips=payload.clip_count,
        note=f"Up to {payload.clip_count} clip(s) (~{payload.clip_duration}s each).",
    )


@router.post("/jobs/upload", response_model=JobRead, status_code=status.HTTP_201_CREATED)
async def create_upload_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None),
    aspect_ratio: AspectRatio = Form("9:16"),
    clip_duration: int = Form(30),
    clip_count: int = Form(3),
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> JobRead:
    """Upload a video file, persist a ClipJob row, and run FFmpeg clipping in the background."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="A video file is required.")

    job_id = uuid.uuid4().hex[:12]
    upload_dir = settings.uploads_dir / job_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename).name
    dest_path = upload_dir / safe_name

    max_bytes = settings.max_upload_mb * 1024 * 1024
    written = 0
    with dest_path.open("wb") as handle:
        while chunk := file.file.read(1024 * 1024):
            written += len(chunk)
            if written > max_bytes:
                handle.close()
                shutil.rmtree(upload_dir, ignore_errors=True)
                raise HTTPException(status_code=413, detail=f"File exceeds {settings.max_upload_mb} MB limit.")
            handle.write(chunk)

    job = ClipJob(
        id=job_id,
        user_id=user.id,
        title=(title or Path(safe_name).stem).strip()[:240] or "Uploaded Video",
        source_type="upload",
        source_filename=safe_name,
        source_path=str(dest_path),
        aspect_ratio=aspect_ratio,
        clip_duration=max(5, min(120, clip_duration)),
        clip_count=max(1, min(10, clip_count)),
        status="queued",
        stage="Queued",
        progress=0,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    background_tasks.add_task(run_job_pipeline, job.id)
    return serialize_job(job)


@router.post("/jobs/url", response_model=JobRead, status_code=status.HTTP_201_CREATED)
async def create_url_job(
    payload: UrlJobRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> JobRead:
    """Queue a clipping job from a remote video URL."""
    job_id = uuid.uuid4().hex[:12]
    clean_url = payload.url.strip()
    job = ClipJob(
        id=job_id,
        user_id=user.id,
        title=(payload.title or clean_url).strip()[:240],
        source_type="url",
        source_url=clean_url,
        aspect_ratio=payload.aspect_ratio,
        clip_duration=payload.clip_duration,
        clip_count=payload.clip_count,
        status="queued",
        stage="Queued",
        progress=0,
    )
    session.add(job)
    await session.commit()
    await session.refresh(job)

    background_tasks.add_task(run_job_pipeline, job.id)
    return serialize_job(job)


@router.get("/jobs", response_model=list[JobRead])
async def list_jobs(
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> list[JobRead]:
    """List clipping projects belonging to the signed-in user."""
    stmt = (
        select(ClipJob)
        .where(ClipJob.user_id == user.id)
        .order_by(ClipJob.created_at.desc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [serialize_job(row) for row in rows]


@router.get("/jobs/{job_id}", response_model=JobRead)
async def get_job(
    job_id: str,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> JobRead:
    """Fetch status and generated clips for a single job."""
    job = await session.get(ClipJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")
    return serialize_job(job)


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def delete_job(
    job_id: str,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> Response:
    """Delete a job and remove its stored uploads and rendered clips."""
    job = await session.get(ClipJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")

    await session.delete(job)
    await session.commit()

    shutil.rmtree(settings.uploads_dir / job_id, ignore_errors=True)
    shutil.rmtree(settings.outputs_dir / job_id, ignore_errors=True)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/jobs/{job_id}/download-all")
async def download_all_clips(
    job_id: str,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> FileResponse:
    """Bundle all generated clips in a job into a downloadable ZIP archive."""
    job = await session.get(ClipJob, job_id)
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found.")
    if not job.clips:
        raise HTTPException(status_code=400, detail="No clips available to export.")

    out_dir = settings.outputs_dir / job_id
    zip_path = out_dir / f"{job_id}_clips.zip"
    build_zip_archive(out_dir, [c.filename for c in job.clips], zip_path)
    return FileResponse(zip_path, media_type="application/zip", filename=f"{job_id}_clips.zip")


@router.get("/media/{job_id}/{filename}")
async def get_media(job_id: str, filename: str) -> FileResponse:
    """Stream a rendered clip MP4 file."""
    safe_name = Path(filename).name
    file_path = settings.outputs_dir / job_id / safe_name
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Clip file not found.")
    return FileResponse(file_path, media_type="video/mp4", filename=safe_name)
