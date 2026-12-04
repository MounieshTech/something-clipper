"""In-memory job runner and FFmpeg clip extraction pipeline."""

from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from threading import Lock

from .config import settings
from .models import AspectRatio, ClipOutput, JobResponse

_ASPECT_SCALES: dict[AspectRatio, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}


class JobStore:
    """Thread-safe store tracking active and completed video jobs."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobResponse] = {}
        self._lock = Lock()

    def create(self, aspect_ratio: AspectRatio) -> JobResponse:
        job_id = uuid.uuid4().hex[:12]
        job = JobResponse(
            job_id=job_id,
            status="queued",
            stage="Queued",
            progress=0,
            aspect_ratio=aspect_ratio,
        )
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> JobResponse | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job else None

    def update(self, job_id: str, **changes: object) -> None:
        with self._lock:
            current = self._jobs.get(job_id)
            if current is None:
                return
            self._jobs[job_id] = current.model_copy(update=changes)


job_store = JobStore()


def binary_available(name: str) -> bool:
    """Return True if an external CLI binary exists on PATH."""
    return shutil.which(name) is not None


def _probe_duration(video_path: Path) -> float:
    """Read media duration in seconds using ffprobe."""
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    payload = json.loads(result.stdout or "{}")
    duration = float(payload.get("format", {}).get("duration", 0.0))
    if duration <= 0:
        raise ValueError("Could not determine a valid video duration.")
    return duration


def _build_crop_filter(aspect_ratio: AspectRatio) -> str:
    """Return an FFmpeg video filter string that center-crops and scales cleanly."""
    target_w, target_h = _ASPECT_SCALES[aspect_ratio]
    target_ar = target_w / target_h
    return (
        f"crop='if(gt(iw/ih,{target_ar:.6f}),ih*{target_ar:.6f},iw)'"
        f":'if(gt(iw/ih,{target_ar:.6f}),ih,iw/{target_ar:.6f})',"
        f"scale={target_w}:{target_h}:flags=lanczos,setsar=1"
    )


def _compute_segments(total_duration: float, clip_duration: int, clip_count: int) -> list[tuple[float, float]]:
    """Compute evenly spaced candidate segments across the source video."""
    span = min(float(clip_duration), total_duration)
    if total_duration <= span or clip_count == 1:
        return [(0.0, round(span, 2))]

    max_start = max(0.0, total_duration - span)
    count = min(clip_count, max(1, int(total_duration // max(5.0, span * 0.5))))
    if count == 1:
        return [(0.0, round(span, 2))]

    step = max_start / (count - 1)
    return [(round(i * step, 2), round(span, 2)) for i in range(count)]


def _render_clip(
    source_path: Path,
    output_path: Path,
    start: float,
    duration: float,
    aspect_ratio: AspectRatio,
) -> None:
    """Cut and reframe one clip segment with FFmpeg."""
    vf = _build_crop_filter(aspect_ratio)
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start),
        "-i",
        str(source_path),
        "-t",
        str(duration),
        "-vf",
        vf,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "22",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)


def run_clip_pipeline(
    job_id: str,
    source_path: Path,
    aspect_ratio: AspectRatio,
    clip_duration: int,
    clip_count: int,
) -> None:
    """Execute probing and FFmpeg clip rendering for a local video file."""
    try:
        if not binary_available("ffmpeg") or not binary_available("ffprobe"):
            raise RuntimeError("ffmpeg and ffprobe must be installed and available on PATH.")

        job_store.update(job_id, status="probing", stage="Probing video metadata", progress=15)
        duration = _probe_duration(source_path)

        segments = _compute_segments(duration, clip_duration, clip_count)
        out_dir = settings.outputs_dir / job_id
        out_dir.mkdir(parents=True, exist_ok=True)

        job_store.update(
            job_id,
            status="processing",
            stage=f"Rendering {len(segments)} clip(s)",
            progress=30,
            source_duration=round(duration, 2),
        )

        clips: list[ClipOutput] = []
        total = len(segments)
        for idx, (start, seg_dur) in enumerate(segments, start=1):
            filename = f"clip_{idx:02d}.mp4"
            out_path = out_dir / filename
            _render_clip(source_path, out_path, start, seg_dur, aspect_ratio)
            clips.append(
                ClipOutput(
                    index=idx,
                    filename=filename,
                    url=f"/api/media/{job_id}/{filename}",
                    start_seconds=start,
                    duration_seconds=seg_dur,
                    aspect_ratio=aspect_ratio,
                )
            )
            progress = 30 + int((idx / total) * 65)
            job_store.update(
                job_id,
                stage=f"Rendered {idx}/{total} clip(s)",
                progress=progress,
                clips=clips,
            )

        job_store.update(job_id, status="completed", stage="Completed", progress=100, clips=clips)
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip().splitlines()[-1:] or ["FFmpeg execution failed."]
        job_store.update(job_id, status="failed", stage="Failed", error=stderr[0])
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", stage="Failed", error=str(exc))


def run_url_pipeline(
    job_id: str,
    url: str,
    aspect_ratio: AspectRatio,
    clip_duration: int,
    clip_count: int,
) -> None:
    """Download a remote video with yt-dlp and pass it into the clip pipeline."""
    try:
        if not binary_available("yt-dlp"):
            raise RuntimeError("yt-dlp is not installed on the server. Upload a local MP4/MOV or install yt-dlp.")

        job_store.update(job_id, status="probing", stage="Downloading source URL", progress=10)
        upload_dir = settings.uploads_dir / job_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        out_template = str(upload_dir / "source.%(ext)s")

        subprocess.run(
            ["yt-dlp", "-f", "mp4/bestvideo+bestaudio/best", "--merge-output-format", "mp4", "-o", out_template, url],
            capture_output=True,
            text=True,
            check=True,
        )
        candidates = list(upload_dir.glob("source.*"))
        if not candidates:
            raise RuntimeError("yt-dlp completed without producing a video file.")

        run_clip_pipeline(job_id, candidates[0], aspect_ratio, clip_duration, clip_count)
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip().splitlines()[-1:] or ["URL download failed."]
        job_store.update(job_id, status="failed", stage="Failed", error=stderr[0])
    except Exception as exc:  # noqa: BLE001
        job_store.update(job_id, status="failed", stage="Failed", error=str(exc))
