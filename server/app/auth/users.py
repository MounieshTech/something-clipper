"""FastAPI Users setup: Google OAuth2, JWT backend, and gated dev test login."""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi_users import BaseUserManager, FastAPIUsers, UUIDIDMixin
from fastapi_users.authentication import AuthenticationBackend, BearerTransport, JWTStrategy
from fastapi_users.db import SQLAlchemyUserDatabase
from httpx_oauth.clients.google import GoogleOAuth2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.db import get_async_session
from ..models.user import OAuthAccount, User
from ..schemas.user import AuthProvidersResponse, DevLoginRequest, TokenResponse, UserCreate


class UserManager(UUIDIDMixin, BaseUserManager[User, uuid.UUID]):
    """Handles user lifecycle hooks for FastAPI Users."""

    reset_password_token_secret = settings.jwt_secret
    verification_token_secret = settings.jwt_secret


async def get_user_db(
    session: AsyncSession = Depends(get_async_session),
) -> AsyncGenerator[SQLAlchemyUserDatabase[User, uuid.UUID], None]:
    yield SQLAlchemyUserDatabase(session, User, OAuthAccount)


async def get_user_manager(
    user_db: SQLAlchemyUserDatabase[User, uuid.UUID] = Depends(get_user_db),
) -> AsyncGenerator[UserManager, None]:
    yield UserManager(user_db)


bearer_transport = BearerTransport(tokenUrl="api/auth/dev-login")


def get_jwt_strategy() -> JWTStrategy[User, uuid.UUID]:
    return JWTStrategy(secret=settings.jwt_secret, lifetime_seconds=settings.jwt_lifetime_seconds)


auth_backend = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])
current_active_user = fastapi_users.current_user(active=True)

google_oauth_client = GoogleOAuth2(
    settings.google_oauth_client_id or "unset-client-id",
    settings.google_oauth_client_secret or "unset-client-secret",
)

auth_meta_router = APIRouter(prefix="/api/auth", tags=["auth"])


@auth_meta_router.get("/providers", response_model=AuthProvidersResponse)
async def get_auth_providers() -> AuthProvidersResponse:
    """Report active authentication providers to the frontend."""
    return AuthProvidersResponse(
        google_enabled=True,
        google_configured=settings.google_oauth_configured,
        dev_login_enabled=settings.enable_dev_auth,
        dev_user_email=settings.dev_user_email if settings.enable_dev_auth else None,
    )


@auth_meta_router.post("/dev-login", response_model=TokenResponse)
async def dev_login(
    payload: DevLoginRequest | None = None,
    session: AsyncSession = Depends(get_async_session),
    user_manager: UserManager = Depends(get_user_manager),
) -> TokenResponse:
    """Issue a JWT for a dummy user when ENABLE_DEV_AUTH=true (disabled in production)."""
    if not settings.enable_dev_auth:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Development login is disabled. Please sign in with Google.",
        )

    email = (payload.email if payload and payload.email else settings.dev_user_email).strip().lower()
    full_name = (payload.full_name if payload and payload.full_name else settings.dev_user_name).strip()

    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None:
        user = await user_manager.create(
            UserCreate(
                email=email,
                password=f"dev-{uuid.uuid4().hex}",
                full_name=full_name,
                is_active=True,
                is_verified=True,
            )
        )

    token = await auth_backend.get_strategy().write_token(user)
    return TokenResponse(access_token=token, token_type="bearer")


@auth_meta_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def logout(_: User = Depends(current_active_user)) -> Response:
    """Stateless JWT logout endpoint; client discards its bearer token."""
    return Response(status_code=status.HTTP_204_NO_CONTENT)
