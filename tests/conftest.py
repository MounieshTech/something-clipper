import httpx
import pytest


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests must never call a real AI provider."""
    def blocked(*args, **kwargs):
        raise httpx.ConnectError("network is disabled in tests")

    monkeypatch.setattr(httpx, "post", blocked)
