"""Database-backed background clipping pipeline and per-clip editor operations."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import async_session_maker
from ..models.job import ClipJob, ClipRecord
from ..schemas.job import AspectRatio, FramingMode, SubtitleStyle
from .ai_service import build_transcript
from .ffmpeg_service import (
    binary_available,
    compute_segments,
    detect_scenes,
    probe_duration,
    render_clip,
    write_ass_subtitles,
)


async def _update_job(job_id: str, **fields: object) -> None:
    async with async_session_maker() as session:
        job = await session.get(ClipJob, job_id)
        if job is None:
            return
        for key, value in fields.items():
            setattr(job, key, value)
        await session.commit()


async def run_job_pipeline(job_id: str) -> None:
    """Execute ingestion (for URLs), probing, scene detection, transcript, and FFmpeg clip export."""
    async with async_session_maker() as session:
        job = await session.get(ClipJob, job_id)
        if job is None:
            return
        source_type = job.source_type
        source_url = job.source_url
        source_path_str = job.source_path
        title = job.title
        aspect_ratio: AspectRatio = job.aspect_ratio  # type: ignore[assignment]
        clip_duration = job.clip_duration
        clip_count = job.clip_count

    try:
        if not binary_available("ffmpeg") or not binary_available("ffprobe"):
            raise RuntimeError("ffmpeg and ffprobe must be installed and available on PATH.")

        if source_type == "url":
            if not source_url:
                raise RuntimeError("Missing video URL.")
            if not binary_available("yt-dlp"):
                raise RuntimeError("yt-dlp is not installed on the server. Upload a local MP4/MOV instead.")
            await _update_job(job_id, status="probing", stage="Downloading video from URL", progress=10)
            upload_dir = settings.uploads_dir / job_id
            upload_dir.mkdir(parents=True, exist_ok=True)
            out_template = str(upload_dir / "source.%(ext)s")
            subprocess.run(
                [
                    "yt-dlp",
                    "-f",
                    "mp4/bestvideo+bestaudio/best",
                    "--merge-output-format",
                    "mp4",
                    "-o",
                    out_template,
                    source_url,
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            candidates = list(upload_dir.glob("source.*"))
            if not candidates:
                raise RuntimeError("yt-dlp completed without producing a video file.")
            source_path = candidates[0]
            await _update_job(job_id, source_path=str(source_path), source_filename=source_path.name)
        else:
            if not source_path_str:
                raise RuntimeError("Missing uploaded video path.")
            source_path = Path(source_path_str)

        await _update_job(job_id, status="probing", stage="Probing video & detecting scenes", progress=20)
        duration = probe_duration(source_path)
        scenes = detect_scenes(source_path)
        transcript_text, words = build_transcript(source_path, duration, title)
        segments = compute_segments(duration, scenes, clip_duration, clip_count)

        out_dir = settings.outputs_dir / job_id
        out_dir.mkdir(parents=True, exist_ok=True)

        await _update_job(
            job_id,
            status="processing",
            stage=f"Rendering {len(segments)} clip(s)",
            progress=35,
            source_duration=duration,
            scenes_json=json.dumps(scenes),
            transcript_json=json.dumps({"text": transcript_text, "words": words}),
        )

        total = len(segments)
        for idx, (start, end) in enumerate(segments, start=1):
            filename = f"clip_{idx:02d}.mp4"
            out_path = out_dir / filename
            render_clip(
                source_path=source_path,
                output_path=out_path,
                start_seconds=start,
                end_seconds=end,
                aspect_ratio=aspect_ratio,
            )
            async with async_session_maker() as session:
                record = ClipRecord(
                    job_id=job_id,
                    index=idx,
                    title=f"{title} · Clip {idx}",
                    virality_score=max(70, 95 - (idx - 1) * 4),
                    filename=filename,
                    start_seconds=start,
                    end_seconds=end,
                    duration_seconds=round(end - start, 2),
                    aspect_ratio=aspect_ratio,
                )
                session.add(record)
                job_row = await session.get(ClipJob, job_id)
                if job_row is not None:
                    job_row.progress = 35 + int((idx / total) * 60)
                    job_row.stage = f"Rendered {idx}/{total} clip(s)"
                await session.commit()

        await _update_job(job_id, status="completed", stage="Completed", progress=100)
    except subprocess.CalledProcessError as exc:
        lines = (exc.stderr or "").strip().splitlines()
        msg = lines[-1] if lines else "FFmpeg execution failed."
        await _update_job(job_id, status="failed", stage="Failed", error=msg)
    except Exception as exc:  # noqa: BLE001
        await _update_job(job_id, status="failed", stage="Failed", error=str(exc))


async def get_clip_and_job(
    session: AsyncSession,
    job_id: str,
    clip_index: int,
    user_id: object,
) -> tuple[ClipJob, ClipRecord]:
    """Fetch a clip and its owning job, enforcing user ownership."""
    job = await session.get(ClipJob, job_id)
    if job is None or job.user_id != user_id:
        raise LookupError("Job not found.")
    stmt = select(ClipRecord).where(
        ClipRecord.job_id == job_id,
        ClipRecord.index == clip_index,
    )
    clip = (await session.execute(stmt)).scalar_one_or_none()
    if clip is None:
        raise LookupError("Clip not found.")
    return job, clip


def rerender_clip_file(job: ClipJob, clip: ClipRecord) -> None:
    """Re-render a clip file on disk using its current EDL settings."""
    if not job.source_path:
        raise ValueError("Source video file is missing.")
    source_path = Path(job.source_path)
    out_dir = settings.outputs_dir / job.id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / clip.filename

    ass_path: Path | None = None
    if clip.has_subtitles or (clip.hook_text and clip.hook_text.strip()):
        payload = json.loads(job.transcript_json or '{"words": []}')
        words = [
            w
            for w in payload.get("words", [])
            if float(w["end"]) >= clip.start_seconds and float(w["start"]) <= clip.end_seconds
        ]
        ass_path = out_dir / f"clip_{clip.index:02d}.ass"
        write_ass_subtitles(
            words=words,
            output_ass=ass_path,
            style=clip.subtitle_style,  # type: ignore[arg-type]
            clip_start=clip.start_seconds,
            aspect_ratio=clip.aspect_ratio,  # type: ignore[arg-type]
            clip_duration=clip.duration_seconds,
            include_subtitles=clip.has_subtitles,
            hook_text=clip.hook_text,
        )

    render_clip(
        source_path=source_path,
        output_path=out_path,
        start_seconds=clip.start_seconds,
        end_seconds=clip.end_seconds,
        aspect_ratio=clip.aspect_ratio,  # type: ignore[arg-type]
        framing_mode=clip.framing_mode,  # type: ignore[arg-type]
        crop_x_ratio=clip.crop_x_ratio,
        ass_path=ass_path,
    )
