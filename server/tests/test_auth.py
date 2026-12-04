"""Slice 1 tests: Auth providers, Google OAuth authorize, and gated dev login."""

import httpx
import pytest

from app.core.config import settings


async def test_auth_providers_and_dev_login(client: httpx.AsyncClient) -> None:
    providers = await client.get("/api/auth/providers")
    assert providers.status_code == 200
    data = providers.json()
    assert data["google_enabled"] is True
    assert data["dev_login_enabled"] is True

    login = await client.post("/api/auth/dev-login")
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await client.get("/api/users/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == settings.dev_user_email


async def test_dev_login_blocked_in_production_mode(
    client: httpx.AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "enable_dev_auth", False)

    providers = await client.get("/api/auth/providers")
    assert providers.status_code == 200
    assert providers.json()["dev_login_enabled"] is False

    res = await client.post("/api/auth/dev-login")
    assert res.status_code == 403


async def test_google_authorize_route_exists(client: httpx.AsyncClient) -> None:
    res = await client.get("/api/auth/google/authorize")
    assert res.status_code == 200
    assert "accounts.google.com" in res.json()["authorization_url"]
