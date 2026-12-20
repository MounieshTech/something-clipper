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

import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path

from flask import Flask, Response, abort, jsonify, request, send_from_directory, session
from flask_cors import CORS

from backend import cloud
from backend.jobs import URL_RE, JobManager, OptionError, parse_options
from clipper.config import Settings, get_settings

ALLOWED_VIDEO = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
CLIP_NAME = re.compile(r"^[\w\-. ]+\.mp4$")


def create_app(settings: Settings | None = None, data_dir: str | Path | None = None, session_factory=None) -> Flask:
    settings = settings or get_settings()
    data = Path(data_dir or os.environ.get("CLIPPER_DATA", "data")).resolve()
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("MAX_UPLOAD_MB", "4096")) * 1024 * 1024
    CORS(app, supports_credentials=True, origins=[o for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o])

    kwargs = {"session_factory": session_factory} if session_factory else {}
    jobs = JobManager(data / "jobs", settings, **kwargs)
    app.extensions["jobs"] = jobs

    def error(message: str, status: int):
        return jsonify({"error": message}), status

    def job_or_404(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            abort(404, description="No such job")
        return job

    @app.errorhandler(404)
    def _404(e):
        return error(getattr(e, "description", "Not found"), 404)

    @app.errorhandler(413)
    def _413(e):
        return error("That file is too large.", 413)

    # ---- login (on when APP_PASSWORD is set) ---------------------------------
    password = os.environ.get("APP_PASSWORD", "")
    app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

    @app.before_request
    def require_login():
        open_paths = ("/api/login", "/api/session")
        if password and request.method != "OPTIONS" and request.path not in open_paths and not session.get("ok"):
            return error("Please sign in.", 401)

    @app.get("/api/session")
    def session_info():
        return jsonify({"required": bool(password), "ok": not password or bool(session.get("ok"))})

    @app.post("/api/login")
    def login():
        given = str((request.get_json(silent=True) or {}).get("password", ""))
        if not password or not hmac.compare_digest(given.encode(), password.encode()):
            time.sleep(1)  # slows password guessing
            return error("Wrong password.", 401)
        session["ok"] = True
        return "", 204

    @app.post("/api/logout")
    def logout():
        session.clear()
        return "", 204

    # ---- config -------------------------------------------------------------
    @app.get("/api/config")
    def config():
        return jsonify({
            "cloud_save": cloud.configured(),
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

    @app.post("/api/probe")
    def probe():
        """Look up a link's title, length and picture without downloading the video."""
        url = str((request.get_json(silent=True) or {}).get("url", "")).strip()
        if not URL_RE.match(url):
            return error("Enter a valid http(s) video link.", 400)
        try:
            import yt_dlp
            from clipper.download import ytdlp_extra_opts
            with yt_dlp.YoutubeDL({
                "quiet": True, "no_warnings": True, "noplaylist": True,
                "socket_timeout": 20, "color": "never", "remote_components": ["ejs:github"],
                **ytdlp_extra_opts(),
            }) as ydl:
                info = ydl.extract_info(url, download=False)
        except Exception as exc:
            from clipper.download import explain_error
            app.logger.warning("probe failed for %s: %s", url, exc)  # the real reason shows up in Render's logs
            return error(explain_error(exc), 502)
        thumb = str(info.get("thumbnail") or "")
        return jsonify({"title": info.get("title") or url, "uploader": info.get("uploader") or "",
                        "duration": info.get("duration"), "thumbnail": thumb if thumb.startswith("https://") else ""})

    # ---- jobs ---------------------------------------------------------------
    @app.post("/api/jobs")
    def create_job():
        if not settings.api_key:
            return error("OPENROUTER_API_KEY is not set on the server.", 400)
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
            job = jobs.new_job(label, options)
            folder = jobs.job_dir(job.id) / "input"
            folder.mkdir()
            target = folder / f"video{suffix}"  # our own name: never trust the uploaded one on disk
            upload.save(target)
            jobs.start(job, str(target))
        else:
            body = request.get_json(silent=True) or {}
            url = str(body.get("url", "")).strip()
            if not URL_RE.match(url):
                return error("Enter a valid http(s) video link.", 400)
            title = str(body.get("title") or "").strip()[:200]
            job = jobs.create(url, title or url, options)
        return jsonify(job.to_dict()), 201

    @app.get("/api/jobs")
    def list_jobs():
        return jsonify([{**j.to_dict(since=10**9)} for j in jobs.list()])

    @app.get("/api/jobs/<job_id>")
    def get_job(job_id):
        since = request.args.get("since", default=0, type=int)
        return jsonify(job_or_404(job_id).to_dict(since=max(0, since)))

    @app.get("/api/jobs/<job_id>/events")
    def events(job_id):
        job_or_404(job_id)

        def stream():
            seen = 0
            while True:
                job = jobs.wait_for_change(job_id, seen)
                if job is None:
                    yield "event: gone\ndata: {}\n\n"
                    return
                snapshot = job.to_dict(since=seen)
                seen = snapshot["log_size"]
                yield f"data: {json.dumps(snapshot)}\n\n"
                if job.status not in ("queued", "running"):
                    return

        return Response(stream(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/jobs/<job_id>/more")
    def more(job_id):
        job_or_404(job_id)
        try:
            return jsonify(jobs.request_more(job_id).to_dict(since=10**9))
        except RuntimeError as exc:
            return error(str(exc), 409)

    @app.post("/api/jobs/<job_id>/finish")
    def finish(job_id):
        job_or_404(job_id)
        try:
            return jsonify(jobs.finish(job_id).to_dict(since=10**9)), 202
        except RuntimeError as exc:
            return error(str(exc), 409)

    @app.post("/api/jobs/<job_id>/cancel")
    def cancel(job_id):
        job_or_404(job_id)
        try:
            return jsonify(jobs.cancel(job_id).to_dict(since=10**9))
        except RuntimeError as exc:
            return error(str(exc), 409)

    @app.delete("/api/jobs/<job_id>")
    def delete(job_id):
        job_or_404(job_id)
        try:
            jobs.delete(job_id)
        except RuntimeError as exc:
            return error(str(exc), 409)
        return "", 204

    @app.get("/api/jobs/<job_id>/clips/<filename>")
    def clip_file(job_id, filename):
        job_or_404(job_id)
        if not CLIP_NAME.match(filename):
            abort(404)
        return send_from_directory(
            jobs.clips_dir(job_id).resolve(), filename, mimetype="video/mp4", conditional=True,
            as_attachment=request.args.get("download") == "1")

    @app.post("/api/jobs/<job_id>/clips/<filename>/save")
    def save_clip(job_id, filename):
        clip = next((c for c in job_or_404(job_id).clips if c["file"] == filename), None)
        path = jobs.clips_dir(job_id) / filename
        if clip is None or not path.is_file():
            abort(404)
        if not cloud.configured():
            return error("Saving is not set up. Add SUPABASE_URL and SUPABASE_SECRET_KEY to .env.", 400)
        try:
            cloud.save_clip(path, job_id, clip)
        except cloud.CloudError as exc:
            return error(str(exc), 502)
        jobs.mark_saved(job_id, filename)
        return "", 204

    return app


if __name__ == "__main__":
    app = create_app()  # loads .env
    host = os.environ.get("HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost") and not os.environ.get("APP_PASSWORD"):
        raise SystemExit("Set APP_PASSWORD before opening the app to other computers.")
    app.run(host=host, port=int(os.environ.get("PORT", "5000")), threaded=True)
