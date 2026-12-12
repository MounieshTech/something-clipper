"""Get the source video: a local file passes through, a URL is fetched with yt-dlp."""

from __future__ import annotations

import json
import re
from pathlib import Path


_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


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
        raise yt_dlp.utils.DownloadError(_ANSI_RE.sub("", str(last_exc))) from last_exc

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
