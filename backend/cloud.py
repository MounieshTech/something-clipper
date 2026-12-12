"""Optional cloud copy of a clip in Supabase. Nothing is sent unless the user clicks Save."""

from __future__ import annotations

import os
from pathlib import Path

import httpx

MAX_BYTES = 50 * 1024 * 1024  # Supabase free plan limit per file
BUCKET = "clips"


class CloudError(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.environ.get("SUPABASE_URL") and os.environ.get("SUPABASE_SECRET_KEY"))


def save_clip(path: Path, job_id: str, clip: dict) -> None:
    if path.stat().st_size > MAX_BYTES:
        raise CloudError("This clip is over 50 MB, too large for the free plan. Use Download instead.")
    base = os.environ["SUPABASE_URL"].rstrip("/")
    key = os.environ["SUPABASE_SECRET_KEY"]
    auth = {"apikey": key, "Authorization": f"Bearer {key}"}
    # ASCII-only object name: storage rejects many other characters
    name = f"{job_id}/{path.name.encode('ascii', 'ignore').decode()}"
    row = {"path": name, "job_id": job_id, "title": clip.get("title", ""), "start_s": clip.get("start"),
           "end_s": clip.get("end"), "score": clip.get("score")}
    try:
        with path.open("rb") as f:
            httpx.post(f"{base}/storage/v1/object/{BUCKET}/{name}", content=f.read(), timeout=300,
                       headers={**auth, "Content-Type": "video/mp4", "x-upsert": "true"}).raise_for_status()
        httpx.post(f"{base}/rest/v1/saved_clips?on_conflict=path", json=row, timeout=30,
                   headers={**auth, "Prefer": "resolution=merge-duplicates"}).raise_for_status()
    except httpx.HTTPError as exc:
        raise CloudError(f"Could not save to Supabase: {exc}") from exc
