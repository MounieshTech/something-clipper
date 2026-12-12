import io
import json
import time
from pathlib import Path

import pytest

from backend.app import create_app
from backend.jobs import OptionError, parse_options
from clipper.config import Settings
from clipper.pipeline import NoClipsFound


class FakeSession:
    rounds_available = 2

    def __init__(self, source, options, settings, progress):
        self.source, self.options, self.progress = source, options, progress
        self.round = 0
        self.cleaned = False

    def prepare(self):
        self.progress("download", "Getting video")
        self.progress("transcribe", "Transcribing")

    def make_clips(self):
        self.round += 1
        if self.round > self.rounds_available:
            raise NoClipsFound("No more good moments.")
        clips = self.options.out_dir / "clips"
        clips.mkdir(parents=True, exist_ok=True)
        path = clips / f"clip_{self.round:02d}_demo.mp4"
        path.write_bytes(b"fakevideo")
        return [{"path": path, "title": f"Demo {self.round}", "start": 1.0, "end": 31.0, "score": 8, "reason": "r"}]

    def cleanup(self):
        self.cleaned = True
        return []


@pytest.fixture
def client(tmp_path):
    app = create_app(Settings(api_key="k"), tmp_path, session_factory=FakeSession)
    return app.test_client(), app


def wait_for(c, job_id, states, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        job = c.get(f"/api/jobs/{job_id}").get_json()
        if job["status"] in states:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job stuck: {job['status']}")


def test_option_parsing():
    assert parse_options({"min_len": "25", "captions": False, "focus": "pair", "max_clips": ""}) == {
        "min_len": 25.0, "captions": False, "focus": "pair"}
    for bad in ({"nope": 1}, {"focus": "x"}, {"min_len": 1}, {"captions": "yes"}, {"min_len": 90, "max_len": 30}):
        with pytest.raises(OptionError):
            parse_options(bad)


def test_full_flow_url_more_finish_delete(client):
    c, app = client
    r = c.post("/api/jobs", json={"url": "https://youtu.be/abc", "options": {"max_clips": 3}})
    assert r.status_code == 201
    jid = r.get_json()["id"]
    job = wait_for(c, jid, {"ready"})
    assert job["clips"][0]["file"] == "clip_01_demo.mp4" and job["can_make_more"]
    assert c.get(f"/api/jobs/{jid}/clips/clip_01_demo.mp4").data == b"fakevideo"
    assert "attachment" in c.get(f"/api/jobs/{jid}/clips/clip_01_demo.mp4?download=1").headers["Content-Disposition"]

    assert c.post(f"/api/jobs/{jid}/more").status_code == 200
    job = wait_for(c, jid, {"ready"})
    assert len(job["clips"]) == 2 and job["clips"][1]["round"] == 2

    c.post(f"/api/jobs/{jid}/more")
    job = wait_for(c, jid, {"ready"})
    assert len(job["clips"]) == 2  # nothing new in round 3, still waiting

    assert c.post(f"/api/jobs/{jid}/finish").status_code == 202
    job = wait_for(c, jid, {"finished"})
    assert not job["can_make_more"] and len(job["clips"]) == 2
    assert c.post(f"/api/jobs/{jid}/more").status_code == 409
    assert c.get(f"/api/jobs/{jid}/clips/clip_02_demo.mp4").status_code == 200  # clips survive

    assert c.delete(f"/api/jobs/{jid}").status_code == 204
    assert c.get(f"/api/jobs/{jid}").status_code == 404


def test_upload_and_validation(client):
    c, app = client
    assert c.post("/api/jobs", json={"url": "/etc/passwd"}).status_code == 400   # no local paths
    assert c.post("/api/jobs", json={"url": "file:///etc/passwd"}).status_code == 400
    assert c.post("/api/jobs", json={"url": "https://x.com/v", "options": {"bogus": 1}}).status_code == 400
    bad = c.post("/api/jobs", data={"file": (io.BytesIO(b"x"), "evil.exe")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    ok = c.post("/api/jobs", data={"file": (io.BytesIO(b"vid"), "My Talk.mp4"), "options": json.dumps({"captions": False})},
                content_type="multipart/form-data")
    assert ok.status_code == 201
    job = wait_for(c, ok.get_json()["id"], {"ready"})
    assert job["source"] == "My Talk.mp4"
    assert Path(app.extensions["jobs"].job_dir(job["id"]) / "input" / "video.mp4").read_bytes() == b"vid"


def test_clip_path_traversal_blocked(client):
    c, app = client
    jid = c.post("/api/jobs", json={"url": "https://youtu.be/abc"}).get_json()["id"]
    wait_for(c, jid, {"ready"})
    assert c.get(f"/api/jobs/{jid}/clips/..%2Fjob.json").status_code == 404
    assert c.get(f"/api/jobs/{jid}/clips/secret.txt").status_code == 404


def test_events_stream_ends_when_done(client):
    c, app = client
    jid = c.post("/api/jobs", json={"url": "https://youtu.be/abc"}).get_json()["id"]
    body = c.get(f"/api/jobs/{jid}/events").get_data(as_text=True)
    assert "data:" in body and '"status": "ready"' in body


def test_needs_api_key(tmp_path):
    app = create_app(Settings(api_key=""), tmp_path, session_factory=FakeSession)
    assert app.test_client().post("/api/jobs", json={"url": "https://a.b/c"}).status_code == 400
    assert app.test_client().get("/api/config").get_json()["api_key_set"] is False


def test_watermark_options_match_the_renderer():
    from backend.jobs import OptionError, parse_options

    assert parse_options({"watermark_position": "top-center"}) == {"watermark_position": "top-center"}
    assert parse_options({"watermark_text": ""}) == {"watermark_text": ""}
    for bad in ({"watermark_position": "center"}, {"aspect": "1:1"}):
        with pytest.raises(OptionError):
            parse_options(bad)


def test_clip_download_works_with_relative_data_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = create_app(Settings(api_key="k"), data_dir="rel_data", session_factory=FakeSession)
    c = app.test_client()
    jid = c.post("/api/jobs", json={"url": "https://youtu.be/abc"}).get_json()["id"]
    wait_for(c, jid, {"ready"})
    resp = c.get(f"/api/jobs/{jid}/clips/clip_01_demo.mp4?download=1")
    assert resp.status_code == 200
    assert resp.mimetype == "video/mp4"
    assert "attachment" in resp.headers["Content-Disposition"]
    assert resp.data == b"fakevideo"


def test_youtube_title_used_as_project_label(tmp_path):
    class TitledSession(FakeSession):
        def prepare(self):
            work = self.options.out_dir / "work"
            work.mkdir(parents=True, exist_ok=True)
            (work / "info.json").write_text(json.dumps({"title": "Downloaded Video Title"}), encoding="utf-8")

    app = create_app(Settings(api_key="k"), tmp_path, session_factory=TitledSession)
    c = app.test_client()
    jid1 = c.post("/api/jobs", json={"url": "https://youtu.be/abc", "title": "Probed Video Title"}).get_json()["id"]
    assert wait_for(c, jid1, {"ready"})["source"] == "Probed Video Title"

    jid2 = c.post("/api/jobs", json={"url": "https://youtu.be/xyz"}).get_json()["id"]
    assert wait_for(c, jid2, {"ready"})["source"] == "Downloaded Video Title"

    # Existing saved jobs with a URL label backfill from out/work/info.json on reload
    legacy = tmp_path / "jobs" / "legacy123456"
    (legacy / "out" / "work").mkdir(parents=True)
    (legacy / "out" / "work" / "info.json").write_text(json.dumps({"title": "Saved Legacy Title"}), encoding="utf-8")
    (legacy / "job.json").write_text(json.dumps({
        "id": "legacy123456", "source": "https://youtu.be/old", "options": {}, "status": "ready",
    }), encoding="utf-8")
    reloaded = create_app(Settings(api_key="k"), tmp_path, session_factory=TitledSession).test_client()
    assert reloaded.get("/api/jobs/legacy123456").get_json()["source"] == "Saved Legacy Title"
