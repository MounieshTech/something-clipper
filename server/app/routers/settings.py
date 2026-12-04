"""Per-user BYOK API key management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.users import current_active_user
from ..core.db import get_async_session
from ..models.user import User, UserApiKeys
from ..schemas.user import UserKeysRead, UserKeysUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _mask_key(value: str | None) -> str | None:
    if not value:
        return None
    if len(value) <= 8:
        return "••••" + value[-2:]
    return f"{value[:4]}••••{value[-4:]}"


def _serialize_keys(row: UserApiKeys | None) -> UserKeysRead:
    if row is None:
        return UserKeysRead()
    return UserKeysRead(
        has_gemini_key=bool(row.gemini_api_key),
        gemini_key_preview=_mask_key(row.gemini_api_key),
        has_elevenlabs_key=bool(row.elevenlabs_api_key),
        elevenlabs_key_preview=_mask_key(row.elevenlabs_api_key),
        has_fal_key=bool(row.fal_api_key),
        fal_key_preview=_mask_key(row.fal_api_key),
    )


@router.get("/keys", response_model=UserKeysRead)
async def get_user_keys(
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> UserKeysRead:
    """Return masked BYOK key previews for the authenticated user."""
    stmt = select(UserApiKeys).where(UserApiKeys.user_id == user.id)
    row = (await session.execute(stmt)).scalar_one_or_none()
    return _serialize_keys(row)


@router.put("/keys", response_model=UserKeysRead)
async def update_user_keys(
    payload: UserKeysUpdate,
    user: User = Depends(current_active_user),
    session: AsyncSession = Depends(get_async_session),
) -> UserKeysRead:
    """Save or clear BYOK API keys for the authenticated user."""
    stmt = select(UserApiKeys).where(UserApiKeys.user_id == user.id)
    row = (await session.execute(stmt)).scalar_one_or_none()
    if row is None:
        row = UserApiKeys(user_id=user.id)
        session.add(row)

    if payload.gemini_api_key is not None:
        row.gemini_api_key = payload.gemini_api_key.strip() or None
    if payload.elevenlabs_api_key is not None:
        row.elevenlabs_api_key = payload.elevenlabs_api_key.strip() or None
    if payload.fal_api_key is not None:
        row.fal_api_key = payload.fal_api_key.strip() or None

    await session.commit()
    await session.refresh(row)
    return _serialize_keys(row)
