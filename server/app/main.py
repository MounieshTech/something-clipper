"""FastAPI entrypoint wiring FastAPI Users, Google OAuth, and clipper routers."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth.users import (
    auth_backend,
    auth_meta_router,
    fastapi_users,
    google_oauth_client,
)
from .core.config import settings
from .core.db import create_db_and_tables
from .routers import clips, jobs, settings as settings_router, studio, system
from .schemas.user import UserRead, UserUpdate


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize SQLite tables and local media storage directories."""
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    await create_db_and_tables()
    yield


app = FastAPI(title="something-clipper API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Auth & Users (FastAPI Users: Google OAuth only in production + gated dev-login)
app.include_router(auth_meta_router)
app.include_router(
    fastapi_users.get_oauth_router(
        google_oauth_client,
        auth_backend,
        settings.jwt_secret,
        redirect_url=settings.google_oauth_redirect_url,
        associate_by_email=True,
    ),
    prefix="/api/auth/google",
    tags=["auth"],
)
app.include_router(
    fastapi_users.get_users_router(UserRead, UserUpdate),
    prefix="/api/users",
    tags=["users"],
)

# Domain APIs
app.include_router(system.router)
app.include_router(jobs.router)
app.include_router(clips.router)
app.include_router(settings_router.router)
app.include_router(studio.router)
