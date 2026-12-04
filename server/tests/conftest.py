"""Pytest fixtures providing an isolated SQLite DB, storage dir, and ASGI client."""

from __future__ import annotations

import subprocess
from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import db as db_module
from app.core.config import settings
from app.main import app


@pytest.fixture
async def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[httpx.AsyncClient, None]:
    db_path = tmp_path / "test_clipper.db"
    storage = tmp_path / "storage"
    storage.mkdir(parents=True, exist_ok=True)

    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_path.as_posix()}", future=True)
    test_session_maker = async_sessionmaker(test_engine, expire_on_commit=False)

    monkeypatch.setattr(db_module, "engine", test_engine)
    monkeypatch.setattr(db_module, "async_session_maker", test_session_maker)
    monkeypatch.setattr(settings, "storage_dir", storage)
    monkeypatch.setattr(settings, "enable_dev_auth", True)

    from app.services import pipeline as pipeline_module

    monkeypatch.setattr(pipeline_module, "async_session_maker", test_session_maker)

    async with test_engine.begin() as conn:
        await conn.run_sync(db_module.Base.metadata.create_all)

    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    await test_engine.dispose()


@pytest.fixture
async def auth_headers(client: httpx.AsyncClient) -> dict[str, str]:
    res = await client.post("/api/auth/dev-login")
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_mp4(tmp_path: Path) -> bytes:
    video_path = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=duration=6:size=1280x720:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=6",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(video_path),
        ],
        check=True,
        capture_output=True,
    )
    return video_path.read_bytes()
