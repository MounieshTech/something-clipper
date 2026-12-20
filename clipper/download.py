"""Get the source video: a local file passes through, a URL is fetched with yt-dlp."""

from __future__ import annotations

import base64
import json
import os
import re
import tempfile
from pathlib import Path


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def explain_error(exc: BaseException) -> str:
    """A plain-language reason for a yt-dlp failure (the raw text is logged by the caller)."""
    text = _ANSI_RE.sub("", str(exc)).lower()
    if "not a bot" in text or "sign in to confirm" in text or "confirm you" in text and "bot" in text:
        return ("YouTube is blocking this server (it treats cloud servers as bots). Upload the video file instead, "
                "or ask the site owner to add YouTube cookies (YTDLP_COOKIES_B64) or a residential proxy (YTDLP_PROXY).")
    if "private video" in text or "members-only" in text or "join this channel" in text:
        return "That video is private or members-only."
    if "age" in text and ("restricted" in text or "confirm your age" in text):
        return "That video is age-restricted and needs a signed-in YouTube account (cookies)."
    if "not available in your country" in text or "geo" in text and "restrict" in text:
        return "That video is not available from the server's country."
    if "video unavailable" in text or "removed" in text or "does not exist" in text:
        return "That video is unavailable or was removed."
    if "unsupported url" in text:
        return "That site or link type is not supported. Use a direct video link, or upload the file."
    if "403" in text or "forbidden" in text:
        return "The site refused the download (HTTP 403). Try again later, or upload the file."
    if "timed out" in text or "timeout" in text or "name or service not known" in text or "unable to connect" in text:
        return "Could not reach that site from the server. Try again, or upload the file."
    return "Could not read that link. Check it, or upload the file instead."


def ytdlp_extra_opts() -> dict:
    """Server-side yt-dlp settings from the environment: cookies and/or a proxy.

    YTDLP_COOKIES_B64 : base64 of a Netscape cookies.txt exported from a logged-in browser
    YTDLP_COOKIES     : path to such a file
    YTDLP_PROXY       : e.g. http://user:pass@host:port"""
    opts: dict = {}
    cookie_file = os.environ.get("YTDLP_COOKIES", "")
    blob = os.environ.get("YTDLP_COOKIES_B64", "")
    if blob and not cookie_file:
        try:
            # yt-dlp rewrites this file, so give it a private copy rather than the secret itself
            fd, cookie_file = tempfile.mkstemp(prefix="ytcookies-", suffix=".txt")
            with os.fdopen(fd, "wb") as fh:
                fh.write(base64.b64decode(blob))
        except (ValueError, OSError):
            cookie_file = ""
    elif cookie_file and Path(cookie_file).is_file():
        fd, copy = tempfile.mkstemp(prefix="ytcookies-", suffix=".txt")
        with os.fdopen(fd, "wb") as fh:
            fh.write(Path(cookie_file).read_bytes())
        cookie_file = copy
    if cookie_file:
        opts["cookiefile"] = cookie_file
    if os.environ.get("YTDLP_PROXY"):
        opts["proxy"] = os.environ["YTDLP_PROXY"]
    return opts


def _clear_partial(workdir: Path) -> None:
    for p in workdir.glob("source.*"):
        try:
            p.unlink()
        except OSError:
            pass


def fetch_source(source: str, workdir: Path) -> Path:
    local = Path(source).expanduser()
    if local.is_file():
        return local.resolve()
    if not re.match(r"^https?://", source):
        raise ValueError(f"Not a file or an http(s) URL: {source}")

    import yt_dlp  # imported lazily so tests and local-file runs don't need it

    workdir.mkdir(parents=True, exist_ok=True)
    base_opts = {
        "outtmpl": str(workdir / "source.%(ext)s"),
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "color": "never",
        "remote_components": ["ejs:github"],
        "retries": 3,
        "fragment_retries": 5,
        **ytdlp_extra_opts(),
    }
    fallback_opts = {
        **base_opts,
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
        "extractor_args": {"youtube": {"player_client": ["tv", "web_safari", "web"]}},
    }

    last_exc: Exception | None = None
    for opts in (base_opts, fallback_opts):
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(source, download=True)
                path = Path(ydl.prepare_filename(info))
            break
        except yt_dlp.utils.DownloadError as exc:
            last_exc = exc
            _clear_partial(workdir)
    else:
        raise yt_dlp.utils.DownloadError(explain_error(last_exc) + "\n\n" + _ANSI_RE.sub("", str(last_exc))[-600:]) from last_exc

    _save_info(info, workdir)
    merged = path.with_suffix(".mp4")
    return merged if merged.exists() else path


def _save_info(info: dict, workdir: Path) -> None:
    """Keep the video's title, channel and description: context that helps pick better clips."""
    try:
        keep = {k: info.get(k) for k in ("title", "uploader", "channel", "description", "duration")}
        (workdir / "info.json").write_text(json.dumps(keep, ensure_ascii=False), encoding="utf-8")
    except (OSError, TypeError, ValueError):
        pass
