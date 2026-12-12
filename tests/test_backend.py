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


# ---------------------------------------------------------------- auth, store, storage
import jwt as pyjwt  # noqa: E402

from backend.auth import Auth  # noqa: E402
from backend.storage import R2Storage  # noqa: E402

SECRET = "x" * 40


def token(user, secret=SECRET, exp=3600, aud="authenticated"):
    return pyjwt.encode({"sub": user, "aud": aud, "exp": int(time.time()) + exp}, secret, algorithm="HS256")


def authed(tmp_path, **kw):
    app = create_app(Settings(api_key="k"), tmp_path, session_factory=FakeSession,
                     auth=Auth("s3cret", jwt_secret=SECRET), **kw)
    return app.test_client(), app


def H(user, **kw):
    return {"Authorization": f"Bearer {token(user, **kw)}"}


def test_login_required_and_jobs_are_private(tmp_path):
    c, app = authed(tmp_path)
    assert c.post("/api/jobs", json={"url": "https://a.b/c"}).status_code == 401
    assert c.get("/api/jobs", headers={"Authorization": "Bearer junk"}).status_code == 401
    assert c.get("/api/jobs", headers=H("u1", exp=-10)).status_code == 401
    assert c.get("/api/jobs", headers=H("u1", secret="y" * 40)).status_code == 401
    assert c.get("/api/jobs", headers=H("u1", aud="other")).status_code == 401

    jid = c.post("/api/jobs", json={"url": "https://a.b/c"}, headers=H("alice")).get_json()["id"]
    end = time.time() + 5
    while c.get(f"/api/jobs/{jid}", headers=H("alice")).get_json()["status"] != "ready" and time.time() < end:
        time.sleep(0.02)
    assert len(c.get("/api/jobs", headers=H("alice")).get_json()) == 1
    assert c.get("/api/jobs", headers=H("bob")).get_json() == []
    assert c.get(f"/api/jobs/{jid}", headers=H("bob")).status_code == 404
    assert c.post(f"/api/jobs/{jid}/more", headers=H("bob")).status_code == 404
    assert c.delete(f"/api/jobs/{jid}", headers=H("bob")).status_code == 404

    job = c.get(f"/api/jobs/{jid}", headers=H("alice")).get_json()
    url = job["clips"][0]["url"]
    assert "?t=" in url and c.get(url).status_code == 200            # signed link works without headers
    assert c.get(url.split("?")[0]).status_code == 401                # bare link does not
    other = c.post("/api/jobs", json={"url": "https://a.b/d"}, headers=H("bob")).get_json()["id"]
    assert c.get(f"/api/jobs/{other}/clips/clip_01_demo.mp4?t={job['access']}").status_code in (401, 404)  # token is per job


def test_per_user_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("MAX_ACTIVE_PER_USER", "1")

    class Slow(FakeSession):
        def prepare(self):
            time.sleep(0.4)

    app = create_app(Settings(api_key="k"), tmp_path, session_factory=Slow, auth=Auth("s", jwt_secret=SECRET))
    c = app.test_client()
    assert c.post("/api/jobs", json={"url": "https://a.b/1"}, headers=H("u")).status_code == 201
    assert c.post("/api/jobs", json={"url": "https://a.b/2"}, headers=H("u")).status_code == 429
    assert c.post("/api/jobs", json={"url": "https://a.b/3"}, headers=H("v")).status_code == 201


def test_jobs_survive_restart_in_the_database(tmp_path):
    c, app = authed(tmp_path)
    jid = c.post("/api/jobs", json={"url": "https://a.b/c"}, headers=H("alice")).get_json()["id"]
    end = time.time() + 5
    while c.get(f"/api/jobs/{jid}", headers=H("alice")).get_json()["status"] != "ready" and time.time() < end:
        time.sleep(0.02)
    c2, _ = authed(tmp_path)  # a new process, same data folder
    again = c2.get(f"/api/jobs/{jid}", headers=H("alice")).get_json()
    assert again["status"] == "ready" and again["clips"][0]["title"] == "Demo 1" and not again["can_make_more"]
    assert c2.get(f"/api/jobs/{jid}", headers=H("bob")).status_code == 404
    c2.delete(f"/api/jobs/{jid}", headers=H("alice"))
    c3, _ = authed(tmp_path)
    assert c3.get("/api/jobs", headers=H("alice")).get_json() == []


class FakeS3:
    def __init__(self):
        self.objects = {}

    def upload_file(self, path, bucket, key, ExtraArgs=None):
        self.objects[key] = Path(path).read_bytes()

    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://r2.example/{Params['Key']}?dl={'ResponseContentDisposition' in Params}"

    def list_objects_v2(self, Bucket, Prefix):
        return {"Contents": [{"Key": k} for k in self.objects if k.startswith(Prefix)]}

    def delete_objects(self, Bucket, Delete):
        for o in Delete["Objects"]:
            self.objects.pop(o["Key"], None)


def test_clips_go_to_r2_and_are_removed_with_the_job(tmp_path):
    s3 = FakeS3()
    storage = R2Storage("acc", "k", "s", "bucket", client=s3)
    app = create_app(Settings(api_key="k"), tmp_path, session_factory=FakeSession, storage=storage)
    c = app.test_client()
    jid = c.post("/api/jobs", json={"url": "https://a.b/c"}).get_json()["id"]
    job = wait_for(c, jid, {"ready"})
    key = f"clips/{jid}/clip_01_demo.mp4"
    assert s3.objects[key] == b"fakevideo"
    clip = job["clips"][0]
    assert clip["url"] == f"https://r2.example/{key}?dl=False" and clip["download_url"].endswith("dl=True")
    c.delete(f"/api/jobs/{jid}")
    assert s3.objects == {}


def test_upload_failure_falls_back_to_local_files(tmp_path):
    class Broken(FakeS3):
        def upload_file(self, *a, **k):
            raise OSError("offline")

    app = create_app(Settings(api_key="k"), tmp_path, session_factory=FakeSession,
                     storage=R2Storage("a", "k", "s", "b", client=Broken()))
    c = app.test_client()
    jid = c.post("/api/jobs", json={"url": "https://a.b/c"}).get_json()["id"]
    clip = wait_for(c, jid, {"ready"})["clips"][0]
    assert clip["url"].startswith("/api/jobs/") and c.get(clip["url"]).status_code == 200


def test_database_url_is_normalised():
    from backend.store import make_url
    assert make_url("postgres://u:p@h:5432/db", Path("x")).startswith("postgresql+psycopg://u:p@h")
    assert make_url(None, Path("/tmp/d")).startswith("sqlite:///")
