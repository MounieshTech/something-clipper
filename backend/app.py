"""Flask API for the clipper.

    POST   /api/jobs                 JSON {"url", "options"} or multipart (file + options JSON string)
    GET    /api/jobs                 all jobs
    GET    /api/jobs/<id>?since=N    one job (log entries from N on)
    GET    /api/jobs/<id>/events     server-sent events with live progress
    POST   /api/jobs/<id>/more       another round of clips
    POST   /api/jobs/<id>/finish     delete everything except the clips
    DELETE /api/jobs/<id>            remove the job and its clips
    GET    /api/jobs/<id>/clips/<f>  stream a clip (add ?download=1 to save it)
    GET    /api/config               defaults for the form
    GET    /api/models               currently free OpenRouter models
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from flask import Flask, Response, abort, jsonify, redirect, request, send_from_directory
from flask_cors import CORS

from backend.auth import Auth, AuthError
from backend.jobs import URL_RE, JobManager, OptionError, parse_options
from backend.storage import R2Storage
from backend.store import JobStore, make_url
from clipper.config import Settings, get_settings

ALLOWED_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
CLIP_NAME = re.compile(r"^[\w\-. ]+\.mp4$")


def create_app(settings: Settings | None = None, data_dir: str | Path | None = None, session_factory=None,
               auth: Auth | None = None, storage: R2Storage | None = None, database_url: str | None = None) -> Flask:
    settings = settings or get_settings()
    data = Path(data_dir or os.environ.get("CLIPPER_DATA", "data"))
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "4096")) * 1024 * 1024
    CORS(app, origins=[o for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o])

    auth = auth or Auth.from_env()
    if storage is None:
        storage = R2Storage.from_env()
    data.mkdir(parents=True, exist_ok=True)
    store = JobStore(make_url(database_url or os.environ.get("DATABASE_URL"), data))
    kwargs = {"session_factory": session_factory} if session_factory else {}
    jobs = JobManager(
        data / "jobs", settings, store=store,
        on_clip=(lambda job, path: storage.upload(path, job.id)) if storage else None,
        max_active_per_user=int(os.environ.get("MAX_ACTIVE_PER_USER", "2")), **kwargs)
    app.extensions.update(jobs=jobs, auth=auth, store=store)

    def current_user(job_id: str | None = None) -> str:
        """Header login, or (for <video>/SSE) a short-lived link token tied to one job."""
        if job_id is not None:
            linked = auth.check_link_token(request.args.get("t"), job_id)
            if linked:
                return linked
        try:
            return auth.user_from_header(request.headers.get("Authorization"))
        except AuthError as exc:
            abort(401, description=str(exc))

    def present(job, user_id: str, since: int = 0) -> dict:
        """The job as the browser sees it: clip URLs filled in, plus a token for video/SSE links."""
        data = job.to_dict(since=since)
        token = auth.make_link_token(user_id, job.id) if auth.enabled else ""
        data["access"] = token
        suffix = f"?t={token}" if token else ""
        for clip in data["clips"]:
            if clip.get("remote") and storage:
                clip["url"] = storage.url(job.id, clip["file"])
                clip["download_url"] = storage.url(job.id, clip["file"], download=True)
            else:
                base = f"/api/jobs/{job.id}/clips/{clip['file']}"
                clip["url"] = base + suffix
                clip["download_url"] = base + (suffix + "&download=1" if suffix else "?download=1")
        data.pop("user_id", None)
        return data

    def error(message: str, status: int):
        return jsonify({"error": message}), status

    def job_or_404(job_id: str):
        user = current_user(job_id)
        job = jobs.get(job_id)
        if job is None or job.user_id != user:  # someone else's job looks the same as no job
            abort(404, description="No such job")
        return job

    @app.errorhandler(401)
    def _401(e):
        return error(getattr(e, "description", "Please sign in."), 401)

    @app.errorhandler(404)
    def _404(e):
        return error(getattr(e, "description", "Not found"), 404)

    @app.errorhandler(413)
    def _413(e):
        return error("That file is too large.", 413)

    # ---- config -------------------------------------------------------------
    @app.get("/api/config")
    def config():
        return jsonify({
            "auth": auth.enabled,
            "supabase_url": os.environ.get("SUPABASE_URL", ""),
            "supabase_anon_key": os.environ.get("SUPABASE_ANON_KEY", ""),
            "api_key_set": bool(settings.api_key),
            "watermark_text": settings.watermark_text,
            "whisper_model": settings.whisper_model,
            "models": {"pick": settings.models_for("pick"), "review": settings.models_for("review"),
                       "analysis": settings.models_for("analysis")},
            "max_upload_mb": app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
        })

    @app.get("/api/models")
    def models():
        from clipper.models_cmd import fetch_models, free_models
        try:
            return jsonify({"models": free_models(fetch_models(timeout=15))})
        except Exception as exc:
            return error(f"Could not fetch the model list: {exc}", 502)

    # ---- jobs ---------------------------------------------------------------
    @app.post("/api/jobs")
    def create_job():
        user = current_user()
        if not settings.api_key:
            return error("OPENROUTER_API_KEY is not set on the server.", 400)
        limit = jobs.max_active_per_user
        if limit and jobs.active_for(user) >= limit:
            return error(f"You already have {limit} jobs running. Wait for one to finish.", 429)
        if request.files:
            raw_options = request.form.get("options", "{}")
        else:
            body = request.get_json(silent=True) or {}
            raw_options = body.get("options", {})
        try:
            options = parse_options(json.loads(raw_options) if isinstance(raw_options, str) else raw_options)
        except (OptionError, ValueError) as exc:
            return error(str(exc), 400)

        if request.files:
            upload = request.files.get("file")
            suffix = Path(upload.filename or "").suffix.lower() if upload else ""
            if upload is None or suffix not in ALLOWED_VIDEO:
                return error("Upload a video file (" + ", ".join(sorted(ALLOWED_VIDEO)) + ").", 400)
            label = Path(upload.filename).name[:120]
            job = jobs.new_job(label, options, user)
            folder = jobs.job_dir(job.id) / "input"
            folder.mkdir()
            target = folder / f"video{suffix}"  # our own name: never trust the uploaded one on disk
            upload.save(target)
            jobs.start(job, str(target))
        else:
            url = str((request.get_json(silent=True) or {}).get("url", "")).strip()
            if not URL_RE.match(url):
                return error("Enter a valid http(s) video link.", 400)
            job = jobs.create(url, url, options, user)
        return jsonify(present(job, user)), 201

    @app.get("/api/jobs")
    def list_jobs():
        user = current_user()
        return jsonify([present(j, user, since=10**9) for j in jobs.list(user)])

    @app.get("/api/jobs/<job_id>")
    def get_job(job_id):
        since = request.args.get("since", default=0, type=int)
        job = job_or_404(job_id)
        return jsonify(present(job, job.user_id, since=max(0, since)))

    @app.get("/api/jobs/<job_id>/events")
    def events(job_id):
        owner = job_or_404(job_id).user_id

        def stream():
            seen = 0
            while True:
                job = jobs.wait_for_change(job_id, seen)
                if job is None:
                    yield "event: gone\ndata: {}\n\n"
                    return
                snapshot = present(job, owner, since=seen)
                seen = snapshot["log_size"]
                yield f"data: {json.dumps(snapshot)}\n\n"
                if job.status not in ("queued", "running"):
                    return

        return Response(stream(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/jobs/<job_id>/more")
    def more(job_id):
        owner = job_or_404(job_id).user_id
        try:
            return jsonify(present(jobs.request_more(job_id), owner, since=10**9))
        except RuntimeError as exc:
            return error(str(exc), 409)

    @app.post("/api/jobs/<job_id>/finish")
    def finish(job_id):
        owner = job_or_404(job_id).user_id
        try:
            return jsonify(present(jobs.finish(job_id), owner, since=10**9)), 202
        except RuntimeError as exc:
            return error(str(exc), 409)

    @app.delete("/api/jobs/<job_id>")
    def delete(job_id):
        job_or_404(job_id)
        try:
            jobs.delete(job_id)
        except RuntimeError as exc:
            return error(str(exc), 409)
        if storage:
            try:
                storage.delete_job(job_id)
            except Exception:
                pass
        return "", 204

    @app.get("/api/jobs/<job_id>/clips/<filename>")
    def clip_file(job_id, filename):
        job_or_404(job_id)
        if not CLIP_NAME.match(filename):
            abort(404)
        return send_from_directory(
            jobs.clips_dir(job_id), filename, mimetype="video/mp4", conditional=True,
            as_attachment=request.args.get("download") == "1")

    return app


if __name__ == "__main__":
    create_app().run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), threaded=True)
