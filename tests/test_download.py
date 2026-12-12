from pathlib import Path
from types import SimpleNamespace

import pytest
import yt_dlp

from backend.app import create_app
from clipper.config import Settings
from clipper.download import fetch_source


def test_fetch_source_sets_remote_components_and_falls_back_on_403(tmp_path, monkeypatch):
    seen_opts = []

    class FakeYDL:
        def __init__(self, opts):
            seen_opts.append(opts)
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            if len(seen_opts) == 1:
                (tmp_path / "source.mp4.part").write_bytes(b"partial")
                raise yt_dlp.utils.DownloadError("\x1b[0;31mERROR:\x1b[0m HTTP Error 403: Forbidden")
            (tmp_path / "source.mp4").write_bytes(b"ok")
            return {"title": "demo", "ext": "mp4"}

        def prepare_filename(self, info):
            return str(tmp_path / "source.mp4")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    out = fetch_source("https://youtu.be/abc", tmp_path)

    assert out == tmp_path / "source.mp4"
    assert not (tmp_path / "source.mp4.part").exists()
    assert len(seen_opts) == 2
    assert seen_opts[0]["remote_components"] == ["ejs:github"]
    assert seen_opts[0]["color"] == "never"
    assert "extractor_args" in seen_opts[1]


def test_fetch_source_strips_ansi_when_all_attempts_fail(tmp_path, monkeypatch):
    class FailingYDL:
        def __init__(self, opts):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def extract_info(self, url, download=True):
            raise yt_dlp.utils.DownloadError("\x1b[0;31mERROR:\x1b[0m HTTP Error 403: Forbidden")

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FailingYDL)
    with pytest.raises(yt_dlp.utils.DownloadError, match=r"^ERROR: HTTP Error 403: Forbidden$"):
        fetch_source("https://youtu.be/abc", tmp_path)


def test_job_strips_ansi_from_error(tmp_path):
    class BrokenSession:
        def __init__(self, source, options, settings, progress):
            pass

        def prepare(self):
            raise RuntimeError("\x1b[0;31mERROR:\x1b[0m unable to download video data: HTTP Error 403: Forbidden")

    app = create_app(Settings(api_key="k"), tmp_path, session_factory=BrokenSession)
    c = app.test_client()
    jid = c.post("/api/jobs", json={"url": "https://youtu.be/abc"}).get_json()["id"]
    import time
    for _ in range(100):
        job = c.get(f"/api/jobs/{jid}").get_json()
        if job["status"] == "failed":
            break
        time.sleep(0.02)
    assert job["status"] == "failed"
    assert "\x1b" not in job["error"]
    assert job["error"].startswith("ERROR: unable to download video data")
