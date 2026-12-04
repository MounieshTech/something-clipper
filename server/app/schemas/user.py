"""User, authentication provider, and BYOK key schemas."""

from __future__ import annotations

import uuid
from pydantic import BaseModel, Field
from fastapi_users import schemas


class UserRead(schemas.BaseUser[uuid.UUID]):
    """Public user representation returned by FastAPI Users."""

    full_name: str | None = None
    avatar_url: str | None = None


class UserCreate(schemas.BaseUserCreate):
    """User creation schema."""

    full_name: str | None = None


class UserUpdate(schemas.BaseUserUpdate):
    """User profile update schema."""

    full_name: str | None = None
    avatar_url: str | None = None


class AuthProvidersResponse(BaseModel):
    """Tells the frontend which login methods are active in this environment."""

    google_enabled: bool
    google_configured: bool
    dev_login_enabled: bool
    dev_user_email: str | None = None


class DevLoginRequest(BaseModel):
    """Optional overrides for development dummy login."""

    email: str | None = None
    full_name: str | None = None


class TokenResponse(BaseModel):
    """Bearer access token returned on login."""

    access_token: str
    token_type: str = "bearer"


class UserKeysRead(BaseModel):
    """Masked representation of stored user BYOK keys."""

    has_gemini_key: bool = False
    gemini_key_preview: str | None = None
    has_elevenlabs_key: bool = False
    elevenlabs_key_preview: str | None = None
    has_fal_key: bool = False
    fal_key_preview: str | None = None


class UserKeysUpdate(BaseModel):
    """Update payload for user BYOK keys (empty string clears a key)."""

    gemini_api_key: str | None = Field(default=None, max_length=512)
    elevenlabs_api_key: str | None = Field(default=None, max_length=512)
    fal_api_key: str | None = Field(default=None, max_length=512)
