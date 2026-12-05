"""Cut a clip with FFmpeg: optional 9:16 face-following crop plus burned-in captions."""

from __future__ import annotations

import json
import statistics
import subprocess
from pathlib import Path

from clipper.captions import build_ass
from clipper.planner import Clip

OUT_W, OUT_H = 1080, 1920


def probe_dimensions(video: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "json", str(video)],
        check=True, capture_output=True, text=True,
    ).stdout
    stream = json.loads(out)["streams"][0]
    return int(stream["width"]), int(stream["height"])


# --------------------------------------------------------------------------
# Face tracking (OpenCV Haar cascade: ships with opencv, no model download)
# --------------------------------------------------------------------------
def detect_face_centers(video: Path, start: float, end: float, fps: float = 2.0) -> list[tuple[float, float]]:
    """Return [(t_relative_to_clip, face_center_x as 0..1 of frame width)]."""
    import cv2

    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(video))
    centers: list[tuple[float, float]] = []
    try:
        t = 0.0
        while start + t < end:
            cap.set(cv2.CAP_PROP_POS_MSEC, (start + t) * 1000)
            ok, frame = cap.read()
            if not ok:
                break
            h, w = frame.shape[:2]
            scale = 640 / w if w > 640 else 1.0
            small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale != 1.0 else frame
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(max(30, gray.shape[1] // 25),) * 2)
            if len(faces):
                x, _y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                centers.append((t, (x + fw / 2) / gray.shape[1]))
            t += 1.0 / fps
    finally:
        cap.release()
    return centers


def plan_crop_positions(
    centers: list[tuple[float, float]],
    duration: float,
    src_w: int,
    src_h: int,
    window: float = 4.0,
    hysteresis: float = 0.12,
) -> tuple[int, int, list[tuple[float, int]]] | None:
    """Decide the crop box. Returns (crop_w, crop_h, [(t_start, x)]) or None if the
    source is already narrower than 9:16 and needs no crop."""
    crop_h = src_h - (src_h % 2)
    crop_w = int(crop_h * 9 / 16)
    crop_w -= crop_w % 2
    if crop_w >= src_w:
        return None

    max_x = src_w - crop_w
    center_x = max_x // 2
    positions: list[tuple[float, int]] = []
    prev_x = center_x
    t = 0.0
    while t < duration:
        in_window = [cx for (ct, cx) in centers if t <= ct < t + window]
        if in_window:
            target = int(statistics.median(in_window) * src_w - crop_w / 2)
            target = max(0, min(max_x, target)) - (max(0, min(max_x, target)) % 2)
        else:
            target = prev_x
        # Only move when the face has drifted far enough; avoids jitter.
        x = target if abs(target - prev_x) > hysteresis * crop_w or not positions else prev_x
        if not positions or x != positions[-1][1]:
            positions.append((round(t, 3), x))
        prev_x = x
        t += window
    if not positions:
        positions = [(0.0, center_x)]
    return crop_w, crop_h, positions


def crop_x_expression(positions: list[tuple[float, int]]) -> str:
    """Nested if(lt(t,T),x,...) expression for FFmpeg's crop filter."""
    expr = str(positions[-1][1])
    for i in range(len(positions) - 2, -1, -1):
        expr = f"if(lt(t,{positions[i + 1][0]}),{positions[i][1]},{expr})"
    return expr


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------
def build_filter(
    crop: tuple[int, int, list[tuple[float, int]]] | None, ass_name: str | None
) -> str:
    chain: list[str] = []
    if crop is not None:
        crop_w, crop_h, positions = crop
        chain.append(f"crop=w={crop_w}:h={crop_h}:x='{crop_x_expression(positions)}':y=0")
    if crop is not None:
        chain.append(f"scale={OUT_W}:{OUT_H}:flags=lanczos")
    if ass_name:
        chain.append(f"ass={ass_name}")
    return ",".join(chain) if chain else "null"


def render_clip(
    video: Path,
    clip: Clip,
    words: list[dict],
    out_path: Path,
    aspect: str = "9:16",
    captions: bool = True,
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    src_w, src_h = probe_dimensions(video)

    crop = None
    out_w, out_h = src_w, src_h
    if aspect == "9:16":
        centers = detect_face_centers(video, clip.start, clip.end)
        crop = plan_crop_positions(centers, clip.duration, src_w, src_h)
        out_w, out_h = (OUT_W, OUT_H) if crop is not None else (src_w, src_h)
        if crop is None:  # already portrait: just scale
            out_w, out_h = src_w, src_h

    ass_name = None
    if captions and words:
        ass_path = out_path.with_suffix(".ass")
        ass_path.write_text(build_ass(words, clip.start, clip.end, out_w, out_h), encoding="utf-8")
        ass_name = ass_path.name  # ffmpeg runs in this folder: avoids filter-path escaping

    cmd = [
        "ffmpeg", "-y", "-ss", f"{clip.start:.3f}", "-i", str(video.resolve()),
        "-t", f"{clip.duration:.3f}", "-vf", build_filter(crop, ass_name),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path.resolve()),
    ]
    result = subprocess.run(cmd, cwd=out_path.parent, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-600:]}")
    return out_path
