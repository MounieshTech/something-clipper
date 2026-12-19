import threading
import time

from backend.app import create_app
from backend.jobs import JobManager
from clipper.config import Settings
from clipper.planner import plan_clips


def test_requested_clip_count_is_honoured():
    segments = [{"id": i, "start": i * 5.0, "end": i * 5.0 + 4.8, "text": "word " * 11 + "done.",
                 "words": [{"start": i * 5.0 + j * 0.4, "end": i * 5.0 + j * 0.4 + 0.3,
                            "word": "done." if j == 11 else "word"} for j in range(12)]} for i in range(60)]
    reply = '{"clips": [%s]}' % ",".join(
        '{"start_segment": %d, "end_segment": %d, "title": "t", "score": %d}' % (i * 10, i * 10 + 5, 9 if i == 0 else 4)
        for i in range(6))
    asked = []

    def complete(model, messages):
        asked.append(messages[0]["content"])
        return reply

    clips = plan_clips(segments, Settings(api_key="k"), max_clips=5, complete=complete, review=False)
    assert len(clips) == 5
    assert "at most 6 clips" in asked[0]


def test_running_job_can_be_cancelled(tmp_path):
    started, go = threading.Event(), threading.Event()

    class Slow:
        def __init__(self, source, options, settings, progress):
            self.say = progress

        def prepare(self):
            started.set()
            go.wait(5)
            self.say("transcribe", "next step")

    jobs = JobManager(tmp_path, Settings(api_key="k"), session_factory=Slow)
    job = jobs.create("http://x", "x", {})
    assert started.wait(5)
    jobs.cancel(job.id)
    go.set()
    for _ in range(100):
        if job.status == "cancelled":
            break
        time.sleep(0.05)
    assert job.status == "cancelled"


def test_password_protects_the_api(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "secret")
    client = create_app(Settings(api_key="k"), data_dir=tmp_path).test_client()
    assert client.get("/api/jobs").status_code == 401
    assert client.post("/api/login", json={"password": "no"}).status_code == 401
    assert client.post("/api/login", json={"password": "secret"}).status_code == 204
    assert client.get("/api/jobs").status_code == 200


def test_probe_rejects_non_links(tmp_path):
    client = create_app(Settings(api_key="k"), data_dir=tmp_path).test_client()
    assert client.post("/api/probe", json={"url": "file:///etc/passwd"}).status_code == 400


def test_one_clip_means_one_clip():
    segments = [{"id": i, "start": i * 5.0, "end": i * 5.0 + 4.8, "text": "word " * 11 + "done.",
                 "words": [{"start": i * 5.0 + j * 0.4, "end": i * 5.0 + j * 0.4 + 0.3,
                            "word": "done." if j == 11 else "word"} for j in range(12)]} for i in range(360)]
    reply = '{"clips": [%s]}' % ",".join(
        '{"start_segment": %d, "end_segment": %d, "title": "t", "score": 9}' % (i * 30, i * 30 + 5) for i in range(12))
    clips = plan_clips(segments, Settings(api_key="k"), max_clips=1, complete=lambda m, x: reply, review=False)
    assert len(clips) == 1
