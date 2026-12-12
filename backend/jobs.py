"""Background jobs for the web backend.

One worker thread runs one job step at a time (the clipper is CPU-heavy, and the free
tier is a laptop). A job is a ClipSession plus a log the frontend can follow:

    queued -> running -> ready (clips made; waiting for "more" or "finish") -> finished
                     `-> failed
"""

from __future__ import annotations

import json
import queue
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from clipper.config import Settings
from backend.store import JobStore
from clipper.pipeline import ClipSession, NoClipsFound, PipelineOptions

URL_RE = re.compile(r"^https?://\S+$")

# option name -> (type, allowed values / (min, max))
OPTION_SPECS: dict[str, tuple] = {
    "min_len": (float, (5.0, 120.0)),
    "max_len": (float, (10.0, 180.0)),
    "max_clips": (int, (1, 40)),
    "min_score": (float, (0.0, 10.0)),
    "review": (bool, None),
    "captions": (bool, None),
    "caption_position": (str, {"bottom", "middle", "top"}),
    "watermark_text": (str, 40),
    "watermark_position": (str, {"top-right", "top-left", "bottom-right", "bottom-left", "center"}),
    "watermark_opacity": (float, (0.1, 1.0)),
    "split_layout": (bool, None),
    "focus": (str, {"speaker", "pair"}),
    "analysis": (bool, None),
    "subtitles": (str, {"auto", "keep", "off"}),
    "aspect": (str, {"9:16", "16:9", "1:1"}),
    "language": (str, 12),
}


class OptionError(ValueError):
    pass


def parse_options(raw: dict | None) -> dict:
    """Keep only known options, with the right type and range. Raises OptionError."""
    clean: dict = {}
    for key, value in (raw or {}).items():
        if value is None or value == "":
            continue
        if key not in OPTION_SPECS:
            raise OptionError(f"Unknown option: {key}")
        kind, rule = OPTION_SPECS[key]
        try:
            if kind is bool:
                if not isinstance(value, bool):
                    raise ValueError
                clean[key] = value
            elif kind is str:
                value = str(value).strip()
                if isinstance(rule, set):
                    if value not in rule:
                        raise ValueError
                elif len(value) > rule:
                    raise ValueError
                clean[key] = value
            else:
                value = kind(value)
                lo, hi = rule
                if not lo <= value <= hi:
                    raise ValueError
                clean[key] = value
        except (TypeError, ValueError):
            raise OptionError(f"Invalid value for {key}") from None
    if clean.get("min_len", 0) > clean.get("max_len", 1e9):
        raise OptionError("min_len cannot be larger than max_len")
    return clean


@dataclass
class Job:
    id: str
    source_label: str  # what to show the user (URL or file name)
    options: dict
    status: str = "queued"  # queued | running | ready | finished | failed
    stage: str = ""
    error: str = ""
    created: float = field(default_factory=time.time)
    log: list[dict] = field(default_factory=list)  # {"i", "t", "stage", "message"}
    clips: list[dict] = field(default_factory=list)  # {"id","file","title","start","end","score","reason","round"}
    rounds: int = 0
    can_make_more: bool = False
    user_id: str = "local"

    def to_dict(self, since: int = 0) -> dict:
        return {
            "id": self.id, "source": self.source_label, "options": self.options,
            "status": self.status, "stage": self.stage, "error": self.error,
            "created": self.created, "rounds": self.rounds, "can_make_more": self.can_make_more,
            "clips": self.clips, "log": self.log[since:], "log_size": len(self.log),
        }


SessionFactory = Callable[[str, PipelineOptions, Settings, Callable], ClipSession]


class JobManager:
    def __init__(self, root: Path, settings: Settings, session_factory: SessionFactory = ClipSession,
                 store: JobStore | None = None, on_clip: Callable[[Job, Path], None] | None = None,
                 max_active_per_user: int = 0) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.settings = settings
        self.store = store
        self._on_clip = on_clip  # e.g. upload to R2; failures are logged, never fatal
        self.max_active_per_user = max_active_per_user  # 0 = unlimited
        self._factory = session_factory
        self._jobs: dict[str, Job] = {}
        self._sessions: dict[str, ClipSession] = {}
        self._lock = threading.RLock()
        self.changed = threading.Condition(self._lock)
        self._queue: queue.Queue = queue.Queue()
        self._load_saved()
        self._worker = threading.Thread(target=self._run, daemon=True, name="clipper-worker")
        self._worker.start()

    # ---- paths / persistence ------------------------------------------------
    def job_dir(self, job_id: str) -> Path:
        return self.root / job_id

    def clips_dir(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "out" / "clips"

    def _save(self, job: Job) -> None:
        if self.store is None:
            return
        try:
            self.store.save(job.id, job.user_id, job.status, job.created, job.to_dict())
        except Exception:  # a database hiccup must not stop clipping
            pass

    def _load_saved(self) -> None:
        if self.store is None:
            return
        for user_id, data in self.store.load_all():
            try:
                job = Job(
                    id=data["id"], source_label=data.get("source", ""), options=data.get("options", {}),
                    status=data.get("status", "failed"), stage=data.get("stage", ""), error=data.get("error", ""),
                    created=data.get("created", 0.0), log=data.get("log", []), clips=data.get("clips", []),
                    rounds=data.get("rounds", 0), user_id=user_id,
                )
            except KeyError:
                continue
            if job.status in ("queued", "running"):  # the server stopped mid-job
                job.status, job.error = "failed", "The server restarted while this job was running."
            job.can_make_more = False  # the in-memory session is gone
            self._jobs[job.id] = job

    # ---- public API ---------------------------------------------------------
    def active_for(self, user_id: str) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.user_id == user_id and j.status in ("queued", "running"))

    def new_job(self, label: str, options: dict, user_id: str = "local") -> Job:
        """Register a job and make its folder; call start() once the source is ready."""
        job = Job(id=uuid.uuid4().hex[:12], source_label=label, options=options, user_id=user_id)
        self.job_dir(job.id).mkdir(parents=True)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def start(self, job: Job, source: str) -> Job:
        self._log(job, "queued", "Waiting for its turn")
        self._save(job)
        self._queue.put(("start", job.id, source))
        return job

    def create(self, source: str, label: str, options: dict, user_id: str = "local") -> Job:
        return self.start(self.new_job(label, options, user_id), source)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self, user_id: str | None = None) -> list[Job]:
        with self._lock:
            mine = [j for j in self._jobs.values() if user_id is None or j.user_id == user_id]
            return sorted(mine, key=lambda j: j.created, reverse=True)

    def request_more(self, job_id: str) -> Job:
        job = self._need(job_id)
        with self._lock:
            if job.status != "ready" or not job.can_make_more:
                raise RuntimeError("More clips can only be made while the job is waiting after a round.")
            job.status, job.can_make_more = "queued", False
        self._log(job, "queued", "Making more clips: waiting for its turn")
        self._queue.put(("more", job_id, None))
        return job

    def finish(self, job_id: str) -> Job:
        """Delete everything except the finished clips."""
        job = self._need(job_id)
        with self._lock:
            if job.status in ("queued", "running"):
                raise RuntimeError("The job is still working.")
        self._queue.put(("finish", job_id, None))
        return job

    def delete(self, job_id: str) -> None:
        job = self._need(job_id)
        with self._lock:
            if job.status in ("queued", "running"):
                raise RuntimeError("The job is still working.")
            self._jobs.pop(job_id, None)
            self._sessions.pop(job_id, None)
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)
        if self.store is not None:
            try:
                self.store.delete(job_id)
            except Exception:
                pass

    def wait_for_change(self, job_id: str, seen: int, timeout: float = 15.0) -> Job | None:
        """Block until the job's log has grown past `seen` entries (or timeout)."""
        with self.changed:
            job = self._jobs.get(job_id)
            if job and len(job.log) <= seen and job.status in ("queued", "running"):
                self.changed.wait(timeout)
            return self._jobs.get(job_id)

    # ---- internals ----------------------------------------------------------
    def _need(self, job_id: str) -> Job:
        job = self.get(job_id)
        if job is None:
            raise KeyError(job_id)
        return job

    def _log(self, job: Job, stage: str, message: str) -> None:
        with self.changed:
            job.stage = stage
            job.log.append({"i": len(job.log), "t": round(time.time(), 2), "stage": stage, "message": message})
            self.changed.notify_all()

    def _set_status(self, job: Job, status: str, error: str = "") -> None:
        with self.changed:
            job.status, job.error = status, error
            self.changed.notify_all()
        self._save(job)

    def _run(self) -> None:
        while True:
            action, job_id, arg = self._queue.get()
            job = self.get(job_id)
            if job is None:
                continue
            try:
                getattr(self, f"_do_{action}")(job, arg)
            except Exception as exc:  # a job must never kill the worker
                self._log(job, "error", str(exc))
                self._set_status(job, "failed", str(exc))

    def _do_start(self, job: Job, source: str) -> None:
        self._set_status(job, "running")
        opts = PipelineOptions(out_dir=self.job_dir(job.id) / "out", **job.options)
        session = self._factory(source, opts, self.settings, lambda stage, msg: self._log(job, stage, msg))
        with self._lock:
            self._sessions[job.id] = session
        session.prepare()
        self._round(job, session)

    def _do_more(self, job: Job, _arg) -> None:
        session = self._sessions.get(job.id)
        if session is None:
            raise RuntimeError("This job's session is gone (the server restarted).")
        self._set_status(job, "running")
        self._round(job, session)

    def _round(self, job: Job, session: ClipSession) -> None:
        try:
            new = session.make_clips()
        except NoClipsFound as exc:
            self._log(job, "done", str(exc))
            with self._lock:
                job.can_make_more = True
            self._set_status(job, "ready")
            return
        with self._lock:
            job.rounds += 1
            for clip in new:
                path = Path(clip["path"])
                remote = False
                if self._on_clip:
                    try:
                        self._on_clip(job, path)
                        remote = True
                    except Exception as exc:
                        self._log(job, "render", f"Could not upload {path.name} to storage: {exc}")
                job.clips.append({
                    "id": path.stem, "file": path.name, "title": clip.get("title", ""),
                    "start": clip.get("start"), "end": clip.get("end"), "score": clip.get("score"),
                    "reason": clip.get("reason", ""), "round": job.rounds, "remote": remote,
                })
            job.can_make_more = True
        self._log(job, "done", f"Made {len(new)} clip(s)")
        self._set_status(job, "ready")

    def _do_finish(self, job: Job, _arg) -> None:
        session = self._sessions.pop(job.id, None)
        if session is not None:
            session.cleanup()
        # our own copies: the uploaded file and the work folder
        for name in ("input", "out/work"):
            shutil.rmtree(self.job_dir(job.id) / name, ignore_errors=True)
        for leftover in ("transcript.json", "plan.json", "analysis.json"):
            (self.job_dir(job.id) / "out" / leftover).unlink(missing_ok=True)
        job.can_make_more = False
        self._log(job, "done", "Cleaned up. Only the clips are kept.")
        self._set_status(job, "finished")
