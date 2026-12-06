"""Render one clip with FFmpeg.

The video is analysed once (analysis.py), planned (layout.py, tracking.py) and then
drawn with a single filter graph: every layout segment is trimmed out, cropped or
stacked, and the segments are joined and given captions and the watermark. Audio is
copied straight from the source, so it can never go out of sync with the layout.
"""

from __future__ import annotations

import json
import statistics
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from clipper.analysis import Analysis, Sample, analyze
from clipper.captions import build_ass
from clipper.layout import Segment, plan_layout, validate_layout
from clipper.planner import Clip
from clipper.subtitles import cover_filters
from clipper.tracking import crop_x_expression, plan_crop
from clipper.watermark import Watermark

OUT_W, OUT_H = 1080, 1920
SLOT_H = OUT_H // 2  # each person's window when stacked


@dataclass
class RenderOptions:
    aspect: str = "9:16"
    captions: bool = True
    caption_position: str = "bottom"
    watermark: Watermark | None = None
    split_layout: bool = True  # allow the video-call stacked layout
    focus: str = "speaker"  # "speaker": centre who is talking; "pair": centre two faces together
    cover_regions: list = field(default_factory=list)  # burned-in subtitle bands to hide
    save_layout_report: bool = True


def probe_dimensions(video: Path) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
         "-of", "json", str(video)],
        check=True, capture_output=True, text=True,
    ).stdout
    stream = json.loads(out)["streams"][0]
    return int(stream["width"]), int(stream["height"])


def _even(v: float) -> int:
    return int(v) - (int(v) % 2)


def portrait_crop_size(src_w: int, src_h: int) -> tuple[int, int] | None:
    """Size of the 9:16 window inside the source, or None if the source is already that narrow."""
    crop_h = _even(src_h)
    crop_w = _even(crop_h * 9 / 16)
    return None if crop_w >= src_w else (crop_w, crop_h)


# --------------------------------------------------------------------------
# One segment -> filter chain
# --------------------------------------------------------------------------
def _trim(seg: Segment, whole_clip: bool) -> str:
    if whole_clip:
        return ""
    return f"trim=start={seg.start:.3f}:end={seg.end:.3f},setpts=PTS-STARTPTS,"


def _samples_in(analysis: Analysis, seg: Segment) -> list[Sample]:
    inside = [s for s in analysis.samples if seg.start - 1e-6 <= s.t < seg.end]
    if inside:
        return inside
    # a very short segment can fall between samples: use the nearest one
    if analysis.samples:
        return [min(analysis.samples, key=lambda s: abs(s.t - seg.start))]
    return []


def track_chain(
    seg: Segment, analysis: Analysis, label: str, whole_clip: bool, focus: str = "speaker", cover: str = ""
) -> tuple[str, dict]:
    src_w, src_h = analysis.src_w, analysis.src_h
    crop_w, crop_h = portrait_crop_size(src_w, src_h)  # caller guarantees not None
    half = src_w / 2
    if seg.panel == "L":
        region, min_x, max_x = (0.0, half), 0.0, max(0.0, half - crop_w)
    elif seg.panel == "R":
        region, min_x, max_x = (half, float(src_w)), half, max(half, src_w - crop_w)
    else:
        region, min_x, max_x = None, 0.0, float(src_w - crop_w)

    samples = _samples_in(analysis, seg)
    keyframes = plan_crop(samples, crop_w, min_x, max_x, region, t_offset=seg.start, focus=focus)
    if not keyframes:
        keyframes = [(0.0, (min_x + max_x) / 2)]
    expr = crop_x_expression(keyframes)
    chain = (
        f"[0:v]{_trim(seg, whole_clip)}{cover}crop=w={crop_w}:h={crop_h}:x='{expr}':y=0,"
        f"scale={OUT_W}:{OUT_H}:flags=lanczos,setsar=1[{label}]"
    )
    return chain, {"kind": "track", "panel": seg.panel, "keyframes": [(round(t, 3), round(x, 1)) for t, x in keyframes]}


def stack_chain(seg: Segment, analysis: Analysis, label: str, whole_clip: bool, cover: str = "") -> tuple[str, dict]:
    src_w, src_h = analysis.src_w, analysis.src_h
    half = src_w // 2
    samples = _samples_in(analysis, seg)

    def window(panel_x0: int, side: str) -> tuple[int, int, int, int]:
        faces = []
        for s in samples:
            for f in s.faces:
                if (f.cx < half) == (side == "L"):
                    faces.append(f)
        fx = statistics.median(f.cx for f in faces) if faces else panel_x0 + half / 2
        fy = statistics.median(f.cy for f in faces) if faces else src_h / 2
        # largest window with the slot's aspect ratio that fits inside the panel
        cw, ch = half, half * SLOT_H / OUT_W
        if ch > src_h:
            ch, cw = src_h, src_h * OUT_W / SLOT_H
        cw, ch = _even(cw), _even(ch)
        x = min(max(fx - cw / 2, panel_x0), panel_x0 + half - cw)
        y = min(max(fy - ch / 2, 0), src_h - ch)
        return cw, ch, _even(x), _even(y)

    lw, lh, lx, ly = window(0, "L")
    rw, rh, rx, ry = window(half, "R")
    chain = (
        f"[0:v]{_trim(seg, whole_clip)}{cover}split=2[{label}a][{label}b];"
        f"[{label}a]crop={lw}:{lh}:{lx}:{ly},scale={OUT_W}:{SLOT_H}:flags=lanczos[{label}t];"
        f"[{label}b]crop={rw}:{rh}:{rx}:{ry},scale={OUT_W}:{SLOT_H}:flags=lanczos[{label}u];"
        f"[{label}t][{label}u]vstack=inputs=2,setsar=1[{label}]"
    )
    return chain, {"kind": "stack", "left": [lx, ly, lw, lh], "right": [rx, ry, rw, rh]}


def cam_chain(seg: Segment, analysis: Analysis, label: str, whole_clip: bool, cover: str = "") -> tuple[str, dict]:
    """Streamer layout: the screen on top, the webcam (zoomed on the face) below."""
    src_w, src_h = analysis.src_w, analysis.src_h
    fx, fy, fw, fh = seg.cam
    ratio = OUT_W / SLOT_H  # both windows share this shape

    # webcam window: the face with room around it, as large as fits in the frame
    cw = min(fw * 2.8, src_w)
    ch = cw / ratio
    if ch < fh * 2.2:
        ch = min(fh * 2.2, src_h)
        cw = ch * ratio
    if ch > src_h:
        ch, cw = src_h, src_h * ratio
    cw, ch = _even(cw), _even(ch)
    cx0 = _even(min(max(fx - cw / 2, 0), src_w - cw))
    cy0 = _even(min(max(fy - ch / 2, 0), src_h - ch))

    # screen window: as tall as the frame, centred, nudged sideways to leave the webcam out
    gh = src_h
    gw = gh * ratio
    if gw > src_w:
        gw, gh = src_w, src_w / ratio
    gw, gh = _even(gw), _even(gh)
    gx = (src_w - gw) / 2
    cam_l, cam_r = cx0, cx0 + cw
    if gx < cam_r and gx + gw > cam_l:  # overlaps: slide away from the webcam if there is room
        gx = min(gx, cam_l - gw) if cam_l - gw >= 0 else max(gx, cam_r) if cam_r + gw <= src_w else gx
    gx = _even(min(max(gx, 0), src_w - gw))
    gy = _even((src_h - gh) / 2)

    chain = (
        f"[0:v]{_trim(seg, whole_clip)}{cover}split=2[{label}a][{label}b];"
        f"[{label}a]crop={gw}:{gh}:{gx}:{gy},scale={OUT_W}:{SLOT_H}:flags=lanczos[{label}t];"
        f"[{label}b]crop={cw}:{ch}:{cx0}:{cy0},scale={OUT_W}:{SLOT_H}:flags=lanczos[{label}u];"
        f"[{label}t][{label}u]vstack=inputs=2,setsar=1[{label}]"
    )
    return chain, {"kind": "cam", "screen": [gx, gy, gw, gh], "webcam": [cx0, cy0, cw, ch]}


def build_graph(
    segments: list[Segment], analysis: Analysis, ass_name: str | None, focus: str = "speaker", cover: str = ""
) -> tuple[str, list[dict]]:
    """Whole filter graph, ending in the label [v]; plus a per-segment report."""
    whole = len(segments) == 1
    chains: list[str] = []
    report: list[dict] = []
    labels: list[str] = []
    for i, seg in enumerate(segments):
        label = f"s{i}"
        if seg.kind == "cam":
            chain, info = cam_chain(seg, analysis, label, whole, cover)
        elif seg.kind == "stack":
            chain, info = stack_chain(seg, analysis, label, whole, cover)
        else:
            chain, info = track_chain(seg, analysis, label, whole, focus, cover)
        info.update({"start": round(seg.start, 3), "end": round(seg.end, 3)})
        chains.append(chain)
        report.append(info)
        labels.append(f"[{label}]")

    joined = labels[0] if whole else "".join(labels) + f"concat=n={len(labels)}:v=1:a=0"
    if whole:
        # rename the single segment label to the next stage
        chains[0] = chains[0][: chains[0].rindex("[")] + "[vc]"
        tail = ""
    else:
        tail = f";{joined}[vc]"
    graph = ";".join(chains) + tail
    graph += f";[vc]ass={ass_name}[v]" if ass_name else ";[vc]null[v]"
    return graph, report


def passthrough_graph(ass_name: str | None, cover: str = "") -> str:
    tail = f"ass={ass_name}" if ass_name else "null"
    return f"[0:v]{cover}{tail}[v]"


def ffmpeg_failure_message(stderr: str, log_path: Path) -> str:
    """The lines that explain the failure, not just the tail (which is often only fallout)."""
    keywords = ("error", "invalid", "failed", "unable", "no such", "cannot", "not found", "undefined")
    lines = [l.strip() for l in stderr.splitlines() if any(k in l.lower() for k in keywords)]
    shown = lines[:6] if lines else stderr.strip().splitlines()[-6:]
    return "ffmpeg failed:\n  " + "\n  ".join(shown) + f"\n(full ffmpeg output saved to {log_path})"


# --------------------------------------------------------------------------
# Public entry point
# --------------------------------------------------------------------------
def render_clip(
    video: Path,
    clip: Clip,
    words: list[dict],
    out_path: Path,
    options: RenderOptions | None = None,
    analysis: Analysis | None = None,
) -> Path:
    opts = options or RenderOptions()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    src_w, src_h = probe_dimensions(video)

    crop_size = portrait_crop_size(src_w, src_h) if opts.aspect == "9:16" else None
    report: dict = {"aspect": opts.aspect, "source": [src_w, src_h]}

    segments: list[Segment] = []
    if crop_size is not None:
        if analysis is None:
            analysis = analyze(video, clip.start, clip.end, words=words)
        segments, layout_info = plan_layout(analysis, allow_split=opts.split_layout)
        layout_warnings = validate_layout(segments, analysis.src_w, crop_size[0])
        layout_info["warnings"] = layout_warnings
        out_w, out_h = OUT_W, OUT_H
        report.update(layout_info)
    else:
        out_w, out_h = src_w, src_h  # landscape output, or already portrait: no reframing
        report["video_call"] = False

    ass_name = None
    use_captions = opts.captions and bool(words)
    if use_captions or opts.watermark is not None:
        ass_path = out_path.with_suffix(".ass")
        ass_path.write_text(
            build_ass(words if use_captions else [], clip.start, clip.end, out_w, out_h,
                      caption_position=opts.caption_position, watermark=opts.watermark),
            encoding="utf-8",
        )
        ass_name = ass_path.name  # ffmpeg runs in this folder: avoids filter-path escaping

    if crop_size is not None:
        graph, seg_report = build_graph(
            segments, analysis, ass_name, opts.focus,
            cover_filters(opts.cover_regions, src_w, src_h) if opts.cover_regions else "",
        )
        report["render"] = seg_report
    else:
        graph = passthrough_graph(
            ass_name, cover_filters(opts.cover_regions, src_w, src_h) if opts.cover_regions else "")

    cmd = [
        "ffmpeg", "-y", "-ss", f"{clip.start:.3f}", "-i", str(video.resolve()),
        "-t", f"{clip.duration:.3f}", "-filter_complex", graph,
        "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_path.resolve()),
    ]
    result = subprocess.run(cmd, cwd=out_path.parent, capture_output=True, text=True)
    if result.returncode != 0:
        log_path = out_path.with_suffix(".ffmpeg.log")
        log_path.write_text(result.stderr, encoding="utf-8", errors="replace")
        raise RuntimeError(ffmpeg_failure_message(result.stderr, log_path))
    if opts.save_layout_report:
        out_path.with_suffix(".layout.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out_path
