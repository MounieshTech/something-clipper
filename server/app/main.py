"""FastAPI entrypoint for the something-clipper Python server."""

from __future__ import annotations

import shutil
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import settings
from .jobs import binary_available, job_store, run_clip_pipeline, run_url_pipeline
from .models import (
    AppConfigResponse,
    AspectRatio,
    HealthResponse,
    JobResponse,
    UrlJobRequest,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Ensure local storage directories exist on startup."""
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="something-clipper API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Return service health and CLI tool availability."""
    return HealthResponse(
        status="ok",
        ffmpeg_available=binary_available("ffmpeg"),
        ffprobe_available=binary_available("ffprobe"),
        yt_dlp_available=binary_available("yt-dlp"),
    )


@app.get("/api/config", response_model=AppConfigResponse)
def config() -> AppConfigResponse:
    """Expose server limits and optional capabilities to the client."""
    return AppConfigResponse(
        max_upload_mb=settings.max_upload_mb,
        ffmpeg_available=binary_available("ffmpeg"),
        yt_dlp_available=binary_available("yt-dlp"),
    )


@app.post("/api/jobs/upload", response_model=JobResponse)
def create_upload_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    aspect_ratio: AspectRatio = Form("9:16"),
    clip_duration: int = Form(30),
    clip_count: int = Form(3),
) -> JobResponse:
    """Save an uploaded video and queue an FFmpeg clipping job."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="A video file is required.")

    job = job_store.create(aspect_ratio=aspect_ratio)
    upload_dir = settings.uploads_dir / job.job_id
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

    background_tasks.add_task(
        run_clip_pipeline,
        job.job_id,
        dest_path,
        aspect_ratio,
        max(5, min(120, clip_duration)),
        max(1, min(10, clip_count)),
    )
    return job


@app.post("/api/jobs/url", response_model=JobResponse)
def create_url_job(payload: UrlJobRequest, background_tasks: BackgroundTasks) -> JobResponse:
    """Queue a clipping job from a remote video URL."""
    job = job_store.create(aspect_ratio=payload.aspect_ratio)
    background_tasks.add_task(
        run_url_pipeline,
        job.job_id,
        payload.url.strip(),
        payload.aspect_ratio,
        payload.clip_duration,
        payload.clip_count,
    )
    return job


@app.get("/api/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str) -> JobResponse:
    """Fetch current progress and generated clips for a job."""
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@app.get("/api/media/{job_id}/{filename}")
def get_media(job_id: str, filename: str) -> FileResponse:
    """Serve a rendered clip file safely from the outputs directory."""
    safe_name = Path(filename).name
    file_path = settings.outputs_dir / job_id / safe_name
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Clip file not found.")
    return FileResponse(file_path, media_type="video/mp4", filename=safe_name)
