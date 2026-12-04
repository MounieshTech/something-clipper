"""Clipping job and generated clip ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base


class ClipJob(Base):
    """Tracks a video ingestion and clipping pipeline run."""

    __tablename__ = "clip_jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(240), default="Untitled Video")
    source_type: Mapped[str] = mapped_column(String(16), default="upload")
    source_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source_duration: Mapped[float | None] = mapped_column(Float, nullable=True)

    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16")
    clip_duration: Mapped[int] = mapped_column(Integer, default=30)
    clip_count: Mapped[int] = mapped_column(Integer, default=3)

    status: Mapped[str] = mapped_column(String(24), default="queued")
    stage: Mapped[str] = mapped_column(String(160), default="Queued")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    transcript_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    scenes_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    clips: Mapped[list[ClipRecord]] = relationship(
        "ClipRecord",
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="ClipRecord.index",
        lazy="selectin",
    )


class ClipRecord(Base):
    """Single generated short clip belonging to a ClipJob."""

    __tablename__ = "clip_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("clip_jobs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(240), default="Clip")
    hook_text: Mapped[str | None] = mapped_column(String(240), nullable=True)
    virality_score: Mapped[int] = mapped_column(Integer, default=80)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16")
    framing_mode: Mapped[str] = mapped_column(String(32), default="center")
    crop_x_ratio: Mapped[float] = mapped_column(Float, default=0.5)
    has_subtitles: Mapped[bool] = mapped_column(Boolean, default=False)
    subtitle_style: Mapped[str] = mapped_column(String(32), default="pills")
    version: Mapped[int] = mapped_column(Integer, default=1)

    job: Mapped[ClipJob] = relationship("ClipJob", back_populates="clips")
