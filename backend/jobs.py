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
from clipper.pipeline import ClipSession, NoClipsFound, PipelineOptions
from clipper.watermark import POSITIONS as WATERMARK_POSITIONS

class Cancelled(BaseException):
    """Not an Exception, so the pipeline's own error handling cannot swallow it."""


URL_RE = re.compile(r"^https?://\S+$")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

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
    "watermark_position": (str, set(WATERMARK_POSITIONS)),
    "watermark_opacity": (float, (0.1, 1.0)),
    "split_layout": (bool, None),
    "focus": (str, {"speaker", "pair"}),
    "analysis": (bool, None),
    "subtitles": (str, {"auto", "keep", "off"}),
    "aspect": (str, {"9:16", "16:9"}),
    "language": (str, 12),
}


class OptionError(ValueError):
    pass


def parse_options(raw: dict | None) -> dict:
    """Keep only known options, with the right type and range. Raises OptionError."""
    clean: dict = {}
    for key, value in (raw or {}).items():
        if value is None or (value == "" and key != "watermark_text"):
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
                elif len(value) > rule or (key == "language" and not re.fullmatch(r"[a-z]{2,3}", value)):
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

    def to_dict(self, since: int = 0) -> dict:
        return {
            "id": self.id, "source": self.source_label, "options": self.options,
            "status": self.status, "stage": self.stage, "error": self.error,
            "created": self.created, "rounds": self.rounds, "can_make_more": self.can_make_more,
            "clips": self.clips, "log": self.log[since:], "log_size": len(self.log),
        }


SessionFactory = Callable[[str, PipelineOptions, Settings, Callable], ClipSession]


class JobManager:
    def __init__(self, root: Path, settings: Settings, session_factory: SessionFactory = ClipSession) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.settings = settings
        self._factory = session_factory
        self._jobs: dict[str, Job] = {}
        self._sessions: dict[str, ClipSession] = {}
        self._lock = threading.RLock()
        self._cancel: set[str] = set()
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
        try:
            (self.job_dir(job.id) / "job.json").write_text(json.dumps(job.to_dict(), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def _read_video_title(self, job_id: str) -> str:
        info_path = self.job_dir(job_id) / "out" / "work" / "info.json"
        try:
            data = json.loads(info_path.read_text(encoding="utf-8"))
            return str(data.get("title") or "").strip()[:200]
        except (OSError, ValueError, TypeError):
            return ""

    def _sync_title(self, job: Job) -> None:
        if not URL_RE.match(job.source_label):
            return
        title = self._read_video_title(job.id)
        if not title:
            return
        with self.changed:
            job.source_label = title
            self.changed.notify_all()
        self._save(job)

    def _load_saved(self) -> None:
        for meta in sorted(self.root.glob("*/job.json")):
            try:
                data = json.loads(meta.read_text(encoding="utf-8"))
                job = Job(
                    id=data["id"], source_label=data.get("source", ""), options=data.get("options", {}),
                    status=data.get("status", "failed"), stage=data.get("stage", ""), error=data.get("error", ""),
                    created=data.get("created", 0.0), log=data.get("log", []), clips=data.get("clips", []),
                    rounds=data.get("rounds", 0),
                )
            except (OSError, ValueError, KeyError):
                continue
            if job.status in ("queued", "running"):  # the server stopped mid-job
                job.status, job.error = "failed", "The server restarted while this job was running."
            job.can_make_more = False  # the in-memory session is gone
            self._sync_title(job)
            self._jobs[job.id] = job

    # ---- public API ---------------------------------------------------------
    def new_job(self, label: str, options: dict) -> Job:
        """Register a job and make its folder; call start() once the source is ready."""
        job = Job(id=uuid.uuid4().hex[:12], source_label=label, options=options)
        self.job_dir(job.id).mkdir(parents=True)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def start(self, job: Job, source: str) -> Job:
        self._log(job, "queued", "Waiting for its turn")
        self._save(job)
        self._queue.put(("start", job.id, source))
        return job

    def create(self, source: str, label: str, options: dict) -> Job:
        return self.start(self.new_job(label, options), source)

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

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
            job.status, job.can_make_more = "queued", False  # so clients follow the cleanup
        self._log(job, "cleanup", "Cleaning up: waiting for its turn")
        self._queue.put(("finish", job_id, None))
        return job

    def cancel(self, job_id: str) -> Job:
        """Stop a queued job now, or a running one at its next step."""
        job = self._need(job_id)
        with self._lock:
            if job.status not in ("queued", "running") or job.stage == "cleanup":
                raise RuntimeError("There is nothing to cancel.")
            self._cancel.add(job_id)
            queued = job.status == "queued"
        if queued:
            self._cancelled(job)
        else:
            self._log(job, job.stage, "Cancelling: stopping after the current step")
        return job

    def _check_cancel(self, job: Job) -> None:
        if job.id in self._cancel:
            raise Cancelled

    def _cancelled(self, job: Job) -> None:
        """A cancelled "more" round keeps the earlier clips; a cancelled first round ends the job."""
        more = job.rounds > 0 and job.id in self._sessions
        job.can_make_more = more
        self._log(job, "cancelled", "Cancelled")
        self._set_status(job, "ready" if more else "cancelled")

    def mark_saved(self, job_id: str, filename: str) -> None:
        job = self._need(job_id)
        with self._lock:
            for clip in job.clips:
                if clip["file"] == filename:
                    clip["saved"] = True
        self._save(job)

    def delete(self, job_id: str) -> None:
        job = self._need(job_id)
        with self._lock:
            if job.status in ("queued", "running"):
                raise RuntimeError("The job is still working.")
            self._jobs.pop(job_id, None)
            self._sessions.pop(job_id, None)
        shutil.rmtree(self.job_dir(job_id), ignore_errors=True)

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
            if action != "finish" and job.id in self._cancel:
                self._cancel.discard(job.id)  # already marked when it was cancelled
                if job.status != "queued":
                    continue
            try:
                getattr(self, f"_do_{action}")(job, arg)
            except Cancelled:
                self._cancel.discard(job_id)
                self._cancelled(job)
            except Exception as exc:  # a job must never kill the worker
                msg = _ANSI_RE.sub("", str(exc))
                self._log(job, "error", msg)
                self._set_status(job, "failed", msg)

    def _do_start(self, job: Job, source: str) -> None:
        self._set_status(job, "running")
        opts = PipelineOptions(out_dir=self.job_dir(job.id) / "out", **job.options)
        def progress(stage: str, message: str) -> None:
            self._check_cancel(job)
            self._log(job, stage, message)

        session = self._factory(source, opts, self.settings, progress)
        session.check_cancel = lambda: self._check_cancel(job)
        with self._lock:
            self._sessions[job.id] = session
        session.prepare()
        self._sync_title(job)
        self._round(job, session)

    def _do_more(self, job: Job, _arg) -> None:
        session = self._sessions.get(job.id)
        if session is None:
            raise RuntimeError("This job's session is gone (the server restarted).")
        self._set_status(job, "running")
        self._round(job, session)

    def _round(self, job: Job, session: ClipSession) -> None:
        self._check_cancel(job)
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
                job.clips.append({
                    "id": path.stem, "file": path.name, "title": clip.get("title", ""),
                    "start": clip.get("start"), "end": clip.get("end"), "score": clip.get("score"),
                    "reason": clip.get("reason", ""), "round": job.rounds,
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
