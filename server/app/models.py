"""Pydantic request and response models for the clipper API."""

from typing import Literal
from pydantic import BaseModel, Field

AspectRatio = Literal["9:16", "1:1", "16:9"]
JobStatus = Literal["queued", "probing", "processing", "completed", "failed"]


class ClipOutput(BaseModel):
    """Metadata for a single generated clip."""

    index: int
    filename: str
    url: str
    start_seconds: float
    duration_seconds: float
    aspect_ratio: AspectRatio


class UrlJobRequest(BaseModel):
    """Payload to start a clipping job from a video URL."""

    url: str = Field(..., min_length=8)
    aspect_ratio: AspectRatio = "9:16"
    clip_duration: int = Field(default=30, ge=5, le=120)
    clip_count: int = Field(default=3, ge=1, le=10)


class JobResponse(BaseModel):
    """Public status snapshot for a clipping job."""

    job_id: str
    status: JobStatus
    stage: str
    progress: int = Field(ge=0, le=100)
    aspect_ratio: AspectRatio
    source_duration: float | None = None
    clips: list[ClipOutput] = Field(default_factory=list)
    error: str | None = None


class HealthResponse(BaseModel):
    """Health check payload including binary availability."""

    status: str
    ffmpeg_available: bool
    ffprobe_available: bool
    yt_dlp_available: bool


class AppConfigResponse(BaseModel):
    """Public runtime capabilities exposed to the Vite frontend."""

    max_upload_mb: int
    ffmpeg_available: bool
    yt_dlp_available: bool
