"""Video probing, scene detection, reframing, subtitles, and rendering via FFmpeg."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from ..schemas.job import AspectRatio, FramingMode, SubtitleStyle

ASPECT_SCALES: dict[AspectRatio, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}


def binary_available(name: str) -> bool:
    """Return True if a CLI binary exists on PATH."""
    return shutil.which(name) is not None


def probe_duration(video_path: Path) -> float:
    """Return video duration in seconds via ffprobe."""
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
    return round(duration, 2)


def probe_url_duration(url: str) -> float | None:
    """Probe a remote URL duration using yt-dlp --dump-json if available."""
    if not binary_available("yt-dlp"):
        return None
    try:
        res = subprocess.run(
            ["yt-dlp", "--dump-single-json", "--no-playlist", "--skip-download", url],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        data = json.loads(res.stdout or "{}")
        dur = data.get("duration")
        return float(dur) if dur else None
    except Exception:  # noqa: BLE001
        return None


def detect_scenes(video_path: Path, threshold: float = 0.35) -> list[float]:
    """Detect shot boundaries in seconds using FFmpeg's scene filter."""
    if not binary_available("ffmpeg"):
        return [0.0]
    cmd = [
        "ffmpeg",
        "-i",
        str(video_path),
        "-vf",
        f"select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        timestamps = [0.0]
        for match in re.finditer(r"pts_time:([0-9]+(?:\.[0-9]+)?)", result.stderr or ""):
            ts = round(float(match.group(1)), 2)
            if ts - timestamps[-1] >= 2.0:
                timestamps.append(ts)
        return timestamps
    except Exception:  # noqa: BLE001
        return [0.0]


def compute_segments(
    total_duration: float,
    scenes: list[float],
    clip_duration: int,
    clip_count: int,
) -> list[tuple[float, float]]:
    """Compute candidate (start, end) ranges aligned near detected scene boundaries."""
    span = min(float(clip_duration), total_duration)
    if total_duration <= span or clip_count == 1:
        return [(0.0, round(span, 2))]

    max_start = max(0.0, total_duration - span)
    count = min(clip_count, max(1, int(total_duration // max(5.0, span * 0.5))))
    if count == 1:
        return [(0.0, round(span, 2))]

    step = max_start / (count - 1)
    segments: list[tuple[float, float]] = []
    for idx in range(count):
        target_start = idx * step
        nearest_scene = min(
            (s for s in scenes if s <= max_start),
            key=lambda s: abs(s - target_start),
            default=target_start,
        )
        start = nearest_scene if abs(nearest_scene - target_start) <= span * 0.35 else target_start
        start = round(max(0.0, min(max_start, start)), 2)
        end = round(min(total_duration, start + span), 2)
        segments.append((start, end))
    return segments


def build_video_filter(
    aspect_ratio: AspectRatio,
    framing_mode: FramingMode,
    crop_x_ratio: float,
) -> str:
    """Construct an FFmpeg filter graph for cropping, reframing, or blur-background fit."""
    target_w, target_h = ASPECT_SCALES[aspect_ratio]
    target_ar = target_w / target_h
    ratio = max(0.0, min(1.0, crop_x_ratio))

    if framing_mode == "blur-bg":
        return (
            f"split=2[bg][fg];"
            f"[bg]scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
            f"crop={target_w}:{target_h},boxblur=20:5[bg_blur];"
            f"[fg]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease[fg_fit];"
            f"[bg_blur][fg_fit]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )

    y_expr = (
        f"'(ih-oh)*0.2'"
        if framing_mode == "top-bias"
        else "'(ih-oh)/2'"
    )
    return (
        f"crop='if(gt(iw/ih,{target_ar:.6f}),ih*{target_ar:.6f},iw)'"
        f":'if(gt(iw/ih,{target_ar:.6f}),ih,iw/{target_ar:.6f})'"
        f":'(iw-ow)*{ratio:.4f}'"
        f":{y_expr},"
        f"scale={target_w}:{target_h}:flags=lanczos,setsar=1"
    )


def _escape_ffmpeg_path(path: Path) -> str:
    """Escape a filesystem path for FFmpeg filter options (Windows-safe)."""
    posix = path.resolve().as_posix()
    return posix.replace(":", r"\:").replace("'", r"\'")


def _escape_drawtext(text: str) -> str:
    """Escape special characters for FFmpeg drawtext filter."""
    return (
        text.replace("\\", "\\\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
        .replace("%", r"\%")
    )


def write_ass_subtitles(
    words: list[dict[str, float | str]],
    output_ass: Path,
    style: SubtitleStyle,
    clip_start: float,
    aspect_ratio: AspectRatio,
    clip_duration: float = 60.0,
    include_subtitles: bool = True,
    hook_text: str | None = None,
) -> None:
    """Generate an ASS file containing optional styled captions and/or top hook banner."""
    play_w, play_h = ASPECT_SCALES[aspect_ratio]
    primary_color = "&H0000D7FF" if style == "yellow" else "&H00FFFFFF"
    back_color = "&H90000000" if style in {"pills", "dark"} else "&H00000000"
    border_style = 3 if style == "pills" else 1
    outline = 8 if style == "pills" else 3

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_w}\n"
        f"PlayResY: {play_h}\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,Arial,54,{primary_color},&H000000FF,&H00000000,{back_color},"
        f"-1,0,0,0,100,100,0,0,{border_style},{outline},0,2,40,40,180,1\n"
        "Style: HookBanner,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&HB0000000,"
        "-1,0,0,0,100,100,0,0,3,14,0,8,48,48,90,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    def fmt_ts(sec: float) -> str:
        clamped = max(0.0, sec)
        hrs = int(clamped // 3600)
        mins = int((clamped % 3600) // 60)
        secs = clamped % 60
        return f"{hrs}:{mins:02d}:{secs:05.2f}"

    lines = [header]
    if hook_text and hook_text.strip():
        clean_hook = hook_text.strip().replace("\n", " ")
        lines.append(
            f"Dialogue: 1,{fmt_ts(0.0)},{fmt_ts(max(1.0, clip_duration))},HookBanner,,0,0,0,,{clean_hook}\n"
        )

    if include_subtitles:
        chunk_size = 4
        for i in range(0, len(words), chunk_size):
            chunk = words[i : i + chunk_size]
            if not chunk:
                continue
            start = max(0.0, float(chunk[0]["start"]) - clip_start)
            end = max(start + 0.4, float(chunk[-1]["end"]) - clip_start)
            text = " ".join(str(w["word"]) for w in chunk).strip()
            if text:
                lines.append(f"Dialogue: 0,{fmt_ts(start)},{fmt_ts(end)},Default,,0,0,0,,{text}\n")

    output_ass.write_text("".join(lines), encoding="utf-8")


def render_clip(
    source_path: Path,
    output_path: Path,
    start_seconds: float,
    end_seconds: float,
    aspect_ratio: AspectRatio,
    framing_mode: FramingMode = "center",
    crop_x_ratio: float = 0.5,
    ass_path: Path | None = None,
) -> None:
    """Cut, reframe, optionally burn ASS subtitles/hook banner, and encode to MP4."""
    duration = max(0.5, end_seconds - start_seconds)
    base_vf = build_video_filter(aspect_ratio, framing_mode, crop_x_ratio)

    extras: list[str] = []
    if ass_path is not None and ass_path.is_file():
        extras.append(f"ass='{_escape_ffmpeg_path(ass_path)}'")

    is_complex = framing_mode == "blur-bg"
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_seconds),
        "-i",
        str(source_path),
        "-t",
        str(duration),
    ]

    if is_complex:
        if extras:
            full_graph = f"{base_vf}[vtmp];[vtmp]{','.join(extras)}[vout]"
        else:
            full_graph = f"{base_vf}[vout]"
        cmd += ["-filter_complex", full_graph, "-map", "[vout]", "-map", "0:a?"]
    else:
        full_vf = ",".join([base_vf, *extras])
        cmd += ["-vf", full_vf]

    cmd += [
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


def build_zip_archive(output_dir: Path, filenames: list[str], dest_zip: Path) -> Path:
    """Bundle generated clip MP4 files into a single ZIP archive."""
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in filenames:
            path = output_dir / name
            if path.is_file():
                zf.write(path, arcname=name)
    return dest_zip
