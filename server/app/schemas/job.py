"""Schemas for clipping jobs, per-clip editing, and AI studio."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

AspectRatio = Literal["9:16", "1:1", "16:9"]
FramingMode = Literal["center", "blur-bg", "top-bias", "custom"]
SubtitleStyle = Literal["pills", "classic", "yellow", "dark"]
JobStatus = Literal["queued", "probing", "processing", "completed", "failed"]


class HealthResponse(BaseModel):
    """System health and binary availability."""

    status: str
    ffmpeg_available: bool
    ffprobe_available: bool
    yt_dlp_available: bool
    database_ready: bool


class AppConfigResponse(BaseModel):
    """Public runtime limits and auth/capability flags."""

    max_upload_mb: int
    ffmpeg_available: bool
    yt_dlp_available: bool
    google_oauth_configured: bool
    dev_login_enabled: bool


class EstimateRequest(BaseModel):
    """Input for estimating clip count and duration before processing."""

    url: str | None = None
    seconds: float | None = Field(default=None, ge=0)
    clip_duration: int = Field(default=30, ge=5, le=120)
    clip_count: int = Field(default=3, ge=1, le=10)


class EstimateResponse(BaseModel):
    """Estimated duration and planned clip output count."""

    source_duration: float | None = None
    estimated_clips: int
    note: str


class UrlJobRequest(BaseModel):
    """Start a clipping job from a remote video URL."""

    url: str = Field(..., min_length=8)
    title: str | None = Field(default=None, max_length=240)
    aspect_ratio: AspectRatio = "9:16"
    clip_duration: int = Field(default=30, ge=5, le=120)
    clip_count: int = Field(default=3, ge=1, le=10)


class ClipRead(BaseModel):
    """Serialized metadata for one generated clip."""

    index: int
    title: str
    hook_text: str | None = None
    virality_score: int
    filename: str
    url: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    aspect_ratio: AspectRatio
    framing_mode: FramingMode = "center"
    crop_x_ratio: float = 0.5
    has_subtitles: bool = False
    subtitle_style: SubtitleStyle = "pills"
    version: int = 1


class JobRead(BaseModel):
    """Serialized clipping job with its generated clips."""

    job_id: str
    title: str
    source_type: str
    source_filename: str | None = None
    source_url: str | None = None
    source_duration: float | None = None
    aspect_ratio: AspectRatio
    clip_duration: int
    clip_count: int
    status: JobStatus
    stage: str
    progress: int
    error: str | None = None
    created_at: datetime
    clips: list[ClipRead] = Field(default_factory=list)


class TranscriptWord(BaseModel):
    word: str
    start: float
    end: float


class TranscriptResponse(BaseModel):
    job_id: str
    clip_index: int
    text: str
    words: list[TranscriptWord]


class ScenesResponse(BaseModel):
    job_id: str
    clip_index: int
    scenes: list[float]


class EdlResponse(BaseModel):
    job_id: str
    clip_index: int
    start_seconds: float
    end_seconds: float
    aspect_ratio: AspectRatio
    framing_mode: FramingMode
    crop_x_ratio: float
    has_subtitles: bool
    subtitle_style: SubtitleStyle
    hook_text: str | None = None
    version: int


class RerenderRequest(BaseModel):
    start_seconds: float = Field(..., ge=0)
    end_seconds: float = Field(..., gt=0)


class ReframeRequest(BaseModel):
    aspect_ratio: AspectRatio = "9:16"
    framing_mode: FramingMode = "center"
    crop_x_ratio: float = Field(default=0.5, ge=0.0, le=1.0)


class SubtitleRequest(BaseModel):
    style: SubtitleStyle = "pills"
    text_override: str | None = Field(default=None, max_length=1000)


class HookRequest(BaseModel):
    hook_text: str = Field(..., min_length=1, max_length=140)


class StudioTitlesRequest(BaseModel):
    job_id: str | None = None
    topic: str | None = Field(default=None, max_length=500)
    tone: Literal["engaging", "educational", "bold"] = "engaging"


class StudioTitlesResponse(BaseModel):
    titles: list[str]
    description: str
    tags: list[str]
    source: Literal["gemini", "heuristic"]
