"""Decide, over time, which layout each part of a clip uses.

Layouts:
  track  - one 9:16 window that follows the subject (default for any video)
  stack  - video call only: the two call windows stacked, person A on top, B below
  cam    - streamer layout: a small webcam overlay on top of a game/screen. The screen goes
           on top and the webcam below, so the viewer sees both what is happening and who reacts

For a two-window video call we stack only while the two people are going back and
forth. When one person talks for a while, we show just them, full height.
"""

from __future__ import annotations

from dataclasses import dataclass

from clipper.analysis import Analysis, Face, Sample

SEAM_MIN = 3.0  # seam_strength() ratio that counts as "a divider down the middle"


@dataclass
class Segment:
    start: float
    end: float
    kind: str  # "track" or "stack"
    panel: str | None = None  # for "track" inside a video call: "L" or "R"
    cam: tuple[float, float, float, float] | None = None  # "cam": the facecam's face (cx, cy, w, h) in source pixels

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict:
        return {"start": round(self.start, 3), "end": round(self.end, 3), "kind": self.kind, "panel": self.panel,
                "cam": [round(v, 1) for v in self.cam] if self.cam else None}


# --------------------------------------------------------------------------
# Is this a two-window video call?
# --------------------------------------------------------------------------
def panel_faces(sample: Sample, src_w: float) -> tuple[Face | None, Face | None]:
    """Largest face in the left half and in the right half of the frame."""
    left = [f for f in sample.faces if f.cx < src_w / 2]
    right = [f for f in sample.faces if f.cx >= src_w / 2]
    pick = lambda fs: max(fs, key=lambda f: f.area) if fs else None  # noqa: E731
    return pick(left), pick(right)


def _call_geometry_ok(a: Face, b: Face, src_w: float, src_h: float) -> bool:
    """Similar size, level with each other, and neither face reaching deep into the other
    window (a face may touch its own window's edge)."""
    ratio = max(a.area, b.area) / max(1.0, min(a.area, b.area))
    level = abs(a.cy - b.cy) < 0.2 * src_h
    clear = a.cx + a.w / 2 < src_w * 0.58 and b.cx - b.w / 2 > src_w * 0.42
    return ratio < 2.5 and level and clear


def is_video_call(
    analysis: Analysis, min_seam_share: float = 0.6, min_both_share: float = 0.25, min_geometry_share: float = 0.5
) -> bool:
    """Two windows side by side: a straight divider down the middle in most samples, a face
    in each half in a fair share of them (detectors miss faces now and then), and where both
    are found the faces look like two separate call windows."""
    samples = analysis.samples
    if len(samples) < 4:
        return False
    seam_share = sum(s.seam >= SEAM_MIN for s in samples) / len(samples)
    if seam_share < min_seam_share:
        return False
    pairs = []
    for s in samples:
        a, b = panel_faces(s, analysis.src_w)
        if a is not None and b is not None:
            pairs.append((a, b))
    if len(pairs) / len(samples) < min_both_share:
        return False
    good = sum(_call_geometry_ok(a, b, analysis.src_w, analysis.src_h) for a, b in pairs)
    return good / len(pairs) >= min_geometry_share


# --------------------------------------------------------------------------
# Who is speaking?
# --------------------------------------------------------------------------
def speaker_per_sample(analysis: Analysis, margin: float = 1.25, window: int = 5) -> list[str]:
    """"L" or "R" for every sample, from how much each mouth moved (smoothed over a short
    window). Keeps the previous speaker when it is too close to call."""
    n = len(analysis.samples)
    left = [0.0] * n
    right = [0.0] * n
    for i, s in enumerate(analysis.samples):
        a, b = panel_faces(s, analysis.src_w)
        left[i] = a.mouth if a else 0.0
        right[i] = b.mouth if b else 0.0

    def smooth(values: list[float]) -> list[float]:
        out = []
        for i in range(n):
            lo, hi = max(0, i - window // 2), min(n, i + window // 2 + 1)
            out.append(sum(values[lo:hi]) / (hi - lo))
        return out

    ls, rs = smooth(left), smooth(right)
    speakers: list[str] = []
    current = "L" if sum(ls) >= sum(rs) else "R"
    for i in range(n):
        if ls[i] > rs[i] * margin and ls[i] > 0.5:
            current = "L"
        elif rs[i] > ls[i] * margin and rs[i] > 0.5:
            current = "R"
        speakers.append(current)
    return speakers


def call_speakers(analysis: Analysis) -> list[str]:
    """"L" or "R" for every sample. Uses the voice (loudness + speech timing) matched with each
    window's mouth movement when the clip has audio; otherwise mouth movement alone."""
    from clipper.speaker import pick_speakers

    samples = analysis.samples
    if not any(s.audio > 0 for s in samples):
        return speaker_per_sample(analysis)
    signals = {"L": [0.0] * len(samples), "R": [0.0] * len(samples)}
    for i, s in enumerate(samples):
        a, b = panel_faces(s, analysis.src_w)
        signals["L"][i] = a.mouth if a else 0.0
        signals["R"][i] = b.mouth if b else 0.0
    picked = pick_speakers(signals, [s.audio for s in samples], [s.speech for s in samples])
    fallback = speaker_per_sample(analysis)
    out: list[str] = []
    last = None
    for i, who in enumerate(picked):
        last = who or last or fallback[i]
        out.append(last)
    return out


# --------------------------------------------------------------------------
# Plan segments
# --------------------------------------------------------------------------
def plan_call_layout(
    times: list[float],
    speakers: list[str],
    duration: float,
    window: float = 4.0,
    min_segment: float = 3.0,
) -> list[Segment]:
    """Stack while both people spoke within `window` seconds either side; otherwise show
    only the current speaker. Segments shorter than `min_segment` merge into a neighbour
    so the layout never flickers."""
    n = len(times)
    if n == 0:
        return [Segment(0.0, duration, "track", None)]

    labels: list[tuple[str, str | None]] = []
    for i, t in enumerate(times):
        near = {speakers[j] for j in range(n) if abs(times[j] - t) <= window}
        labels.append(("stack", None) if len(near) > 1 else ("track", speakers[i]))

    # group into runs
    runs: list[list] = []  # [start_index, end_index_exclusive, label]
    for i, lab in enumerate(labels):
        if runs and runs[-1][2] == lab:
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1, lab])

    def run_len(r: list) -> float:
        end_t = times[r[1]] if r[1] < n else duration
        return end_t - times[r[0]]

    # merge short runs into the previous one (or the next, for the first run)
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for k, r in enumerate(runs):
            if run_len(r) < min_segment:
                if k > 0:
                    runs[k - 1][1] = r[1]
                    del runs[k]
                else:
                    runs[1][0] = r[0]
                    del runs[0]
                # neighbours may now share a label
                merged: list[list] = []
                for rr in runs:
                    if merged and merged[-1][2] == rr[2]:
                        merged[-1][1] = rr[1]
                    else:
                        merged.append(rr)
                runs = merged
                changed = True
                break

    segments: list[Segment] = []
    for k, (i0, i1, (kind, panel)) in enumerate(runs):
        start = 0.0 if k == 0 else times[i0]
        end = duration if k == len(runs) - 1 else times[i1]
        segments.append(Segment(start, end, kind, panel))
    return segments


def detect_facecam(
    analysis: Analysis, max_face_share: float = 0.22, min_presence: float = 0.5, min_stable: float = 0.7
) -> tuple[float, float, float, float] | None:
    """A webcam overlay: a smallish face that sits in a corner and hardly moves while the
    rest of the picture changes. Returns the face (cx, cy, w, h) in source pixels, or None.

    Faces inside the game are not mistaken for it: they move around and are not stable."""
    W, H = analysis.src_w, analysis.src_h
    samples = analysis.samples
    if len(samples) < 4:
        return None

    def corner(f: Face) -> bool:
        return (f.cx < W * 0.3 or f.cx > W * 0.7) and (f.cy < H * 0.35 or f.cy > H * 0.65)

    cands = []
    for smp in samples:
        c = [f for f in smp.faces if corner(f) and f.w <= W * max_face_share]
        cands.append(max(c, key=lambda f: f.area) if c else None)
    found = [f for f in cands if f is not None]
    if len(found) < len(samples) * min_presence:
        return None
    med = lambda vals: sorted(vals)[len(vals) // 2]  # noqa: E731
    mx, my = med([f.cx for f in found]), med([f.cy for f in found])
    stable = [f for f in found if abs(f.cx - mx) < W * 0.04 and abs(f.cy - my) < H * 0.06]
    if len(stable) < len(found) * min_stable:
        return None
    return mx, my, med([f.w for f in stable]), med([f.h for f in stable])


def plan_layout(analysis: Analysis, allow_split: bool = True) -> tuple[list[Segment], dict]:
    """Segments for the whole clip, plus a small report for debugging."""
    if allow_split and not is_video_call(analysis):
        cam = detect_facecam(analysis)
        if cam is not None:
            segments = [Segment(0.0, analysis.duration, "cam", None, cam)]
            return segments, {"video_call": False, "facecam": True, "segments": [s.to_dict() for s in segments]}
    if allow_split and is_video_call(analysis):
        speakers = call_speakers(analysis)
        times = [s.t for s in analysis.samples]
        segments = plan_call_layout(times, speakers, analysis.duration)
        return segments, {"video_call": True, "segments": [s.to_dict() for s in segments]}
    segments = [Segment(0.0, analysis.duration, "track", None)]
    return segments, {"video_call": False, "segments": [s.to_dict() for s in segments]}


def validate_layout(
    segments: list[Segment],
    src_w: int,
    crop_w: int,
    max_pan_px_s: float | None = None,
) -> list[str]:
    """Deterministic Layout & Framing Director gate.

    Checks for flicker segments (< 0.25s), out-of-bounds crop x coordinates,
    and excessive whip-pan speeds on non-cut steps (dt >= 0.01s).
    """
    warnings: list[str] = []
    max_x = max(0, src_w - crop_w)
    pan_limit = max_pan_px_s if max_pan_px_s is not None else 1.25 * crop_w

    for i, seg in enumerate(segments):
        if seg.end - seg.start < 0.25:
            warnings.append(
                f"Segment {i} ({seg.kind}) duration {seg.end - seg.start:.3f}s < 0.25s flicker guard"
            )
        path = getattr(seg, "path", None) or []
        for t, x in path:
            if x < 0 or x > max_x:
                warnings.append(
                    f"Segment {i} ({seg.kind}) at t={t:.2f}s has out-of-bounds x={x:.1f} (valid [0, {max_x}])"
                )
        for (t0, x0), (t1, x1) in zip(path, path[1:]):
            dt = t1 - t0
            if dt >= 0.01:
                speed = abs(x1 - x0) / dt
                if speed > pan_limit:
                    warnings.append(
                        f"Segment {i} ({seg.kind}) whip-pan {speed:.1f} px/s > {pan_limit:.1f} px/s "
                        f"between t={t0:.2f}s and t={t1:.2f}s"
                    )
    return warnings
