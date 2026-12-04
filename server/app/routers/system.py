"""Health and public runtime configuration endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import get_async_session
from ..schemas.job import AppConfigResponse, HealthResponse
from ..services.ffmpeg_service import binary_available

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health(session: AsyncSession = Depends(get_async_session)) -> HealthResponse:
    """Verify database connectivity and media CLI tool availability."""
    db_ok = True
    try:
        await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        ffmpeg_available=binary_available("ffmpeg"),
        ffprobe_available=binary_available("ffprobe"),
        yt_dlp_available=binary_available("yt-dlp"),
        database_ready=db_ok,
    )


@router.get("/config", response_model=AppConfigResponse)
async def config() -> AppConfigResponse:
    """Expose upload limits, tool flags, and active auth capabilities."""
    return AppConfigResponse(
        max_upload_mb=settings.max_upload_mb,
        ffmpeg_available=binary_available("ffmpeg"),
        yt_dlp_available=binary_available("yt-dlp"),
        google_oauth_configured=settings.google_oauth_configured,
        dev_login_enabled=settings.enable_dev_auth,
    )
