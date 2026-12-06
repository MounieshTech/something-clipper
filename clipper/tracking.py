"""Turn per-sample observations into a smooth horizontal crop path.

All pure functions: no video, no OpenCV. Positions are source pixels; the "crop x"
is the left edge of the 9:16 window.
"""

from __future__ import annotations

from clipper.analysis import Face, Sample

MOTION_MIN_ENERGY = 0.01  # share of pixels moving before we trust the motion position
MAX_KEYFRAMES = 120  # per segment; keeps the FFmpeg command short (Windows allows ~32k chars)
FACE_HOLD_SECONDS = 0.75  # after losing a face, keep the last position this long before using motion


def choose_target(
    sample: Sample,
    crop_w: float,
    region: tuple[float, float] | None = None,
    prev: float | None = None,
    allow_motion: bool = True,
    focus: str = "speaker",
) -> float | None:
    """Where the window should be centred for this sample, or None if nothing to follow.

    focus="speaker" (default): centre the person who is speaking; if nobody is speaking,
    the largest face. focus="pair": centre two or more faces together when they fit in one
    window. With no face at all, follow where the movement is."""
    lo, hi = region if region else (float("-inf"), float("inf"))
    faces = [f for f in sample.faces if lo <= f.cx <= hi]
    if faces:
        if focus == "speaker":
            if sample.speaker is not None:
                talking = [f for f in faces if f.track == sample.speaker]
                if talking:
                    return max(talking, key=lambda f: f.area).cx
                if region is None:
                    return None  # the speaker's face is missing for a moment: hold, do not jump to the listener
        else:
            left = min(f.cx - f.w / 2 for f in faces)
            right = max(f.cx + f.w / 2 for f in faces)
            if len(faces) >= 2 and right - left <= crop_w * 0.85:
                return (left + right) / 2

        def weight(f: Face) -> float:
            w = f.area * f.score
            if prev is not None and abs(f.cx - prev) < crop_w * 0.3:
                w *= 1.4  # stay with the person we were already following
            return w

        return max(faces, key=weight).cx
    if allow_motion and sample.motion_x is not None and sample.motion_energy >= MOTION_MIN_ENERGY \
            and lo <= sample.motion_x <= hi:
        return sample.motion_x
    return None


def build_targets(
    samples: list[Sample], crop_w: float, region: tuple[float, float] | None = None,
    face_hold: float = FACE_HOLD_SECONDS, focus: str = "speaker",
) -> list[float | None]:
    """One target per sample. Faces win; when a face disappears we keep the last position
    for `face_hold` seconds (a blink, a turned head, a motion blur) and only then follow
    the movement instead. None means "keep the window where it is"."""
    targets: list[float | None] = []
    prev: float | None = None
    last_face_t: float | None = None
    for s in samples:
        tgt = choose_target(s, crop_w, region, prev, allow_motion=False, focus=focus)
        if tgt is not None:
            last_face_t = s.t
        elif last_face_t is None or s.t - last_face_t > face_hold:
            tgt = choose_target(s, crop_w, region, prev, allow_motion=True, focus=focus)
        targets.append(tgt)
        if tgt is not None:
            prev = tgt
    return targets


def _fill_gaps(values: list[float | None], default: float) -> list[float]:
    known = [v for v in values if v is not None]
    if not known:
        return [default] * len(values)
    out: list[float] = []
    last = known[0]  # leading gap takes the first known value
    for v in values:
        if v is not None:
            last = v
        out.append(last)
    return out


def smooth_path(
    times: list[float],
    targets: list[float | None],
    cuts: list[bool],
    crop_w: float,
    min_x: float,
    max_x: float,
    dead_zone: float = 0.04,
    follow: float = 0.55,
    max_speed: float = 2.2,
) -> list[float]:
    """Crop left edge for every sample.

    - Gaps hold the last known position (or the first, at the start).
    - Inside a shot: ignore wobble smaller than dead_zone*crop_w, otherwise move a
      fraction `follow` of the way each sample, capped at max_speed*crop_w per second.
    - At a scene cut the window jumps straight to the new subject (no pan across the cut).
    """
    n = len(times)
    if n == 0:
        return []
    centre = (min_x + max_x + crop_w) / 2
    goals = [min(max(g - crop_w / 2, min_x), max_x) for g in _fill_gaps(targets, centre)]

    path: list[float] = []
    pos = goals[0]
    for i in range(n):
        if i == 0 or cuts[i]:
            pos = goals[i]
        else:
            dt = max(1e-3, times[i] - times[i - 1])
            error = goals[i] - pos
            if abs(error) > dead_zone * crop_w:
                step = error * follow
                limit = max_speed * crop_w * dt
                pos += max(-limit, min(limit, step))
        pos = min(max(pos, min_x), max_x)
        path.append(pos)
    return path


def simplify(times: list[float], xs: list[float], cuts: list[bool], tolerance: float = 4.0) -> list[tuple[float, float]]:
    """Drop keyframes that a straight line between their neighbours would reproduce within
    `tolerance` pixels. Scene cuts are always kept as hard steps."""
    if not times:
        return []
    keyframes: list[tuple[float, float]] = []
    i = 0
    n = len(times)
    while i < n:
        # run of samples up to (not including) the next cut
        j = i + 1
        while j < n and not cuts[j]:
            j += 1
        run_t, run_x = times[i:j], xs[i:j]
        keep = [0]
        anchor = 0
        for k in range(2, len(run_t)):
            # does the straight line anchor -> k stay close to every sample between?
            ok = True
            for m in range(anchor + 1, k):
                frac = (run_t[m] - run_t[anchor]) / (run_t[k] - run_t[anchor])
                if abs(run_x[anchor] + frac * (run_x[k] - run_x[anchor]) - run_x[m]) > tolerance:
                    ok = False
                    break
            if not ok:
                keep.append(k - 1)
                anchor = k - 1
        if len(run_t) > 1:
            keep.append(len(run_t) - 1)
        keyframes.extend((run_t[k], run_x[k]) for k in sorted(set(keep)))
        i = j
    return keyframes


def crop_x_expression(keyframes: list[tuple[float, float]], jump: float = 0.001) -> str:
    """FFmpeg expression of t for the crop's x: linear between keyframes, a step where two
    keyframes are `jump` seconds apart or less.

    The terms are added as a balanced tree, not one long a+b+c+... chain: newer FFmpeg
    versions refuse to configure a crop whose expression chain is about 100 terms deep."""
    if not keyframes:
        return "0"
    x0 = keyframes[0][1]
    terms: list[str] = []
    for (t0, x_a), (t1, x_b) in zip(keyframes, keyframes[1:]):
        dx = x_b - x_a
        if abs(dx) < 0.5:
            continue
        span = max(jump, t1 - t0)
        terms.append(f"({dx:.1f})*clip((t-{t0:.3f})/{span:.3f},0,1)")
    if not terms:
        return f"{x0:.1f}"
    return f"{x0:.1f}+{_balanced_sum(terms)}"


def _balanced_sum(terms: list[str]) -> str:
    if len(terms) == 1:
        return terms[0]
    mid = len(terms) // 2
    return f"({_balanced_sum(terms[:mid])}+{_balanced_sum(terms[mid:])})"


def with_cut_steps(
    times: list[float], xs: list[float], cuts: list[bool], step: float = 0.001
) -> tuple[list[float], list[float], list[bool]]:
    """At each cut, add a keyframe just before it holding the old position, so the move is a
    clean jump at the cut instead of a slide across the previous 1/fps seconds."""
    t_out: list[float] = []
    x_out: list[float] = []
    c_out: list[bool] = []
    for i, (t, x, c) in enumerate(zip(times, xs, cuts)):
        if c and i > 0:
            t_out.append(t - step)
            x_out.append(xs[i - 1])
            c_out.append(False)
        t_out.append(t)
        x_out.append(x)
        c_out.append(c)
    return t_out, x_out, c_out


def plan_crop(
    samples: list[Sample],
    crop_w: float,
    min_x: float,
    max_x: float,
    region: tuple[float, float] | None = None,
    t_offset: float = 0.0,
    focus: str = "speaker",
) -> list[tuple[float, float]]:
    """Keyframes (time, crop x) for a run of samples. t_offset is subtracted from the
    times, so the expression can use time relative to a segment start."""
    if not samples:
        return []
    times = [s.t - t_offset for s in samples]
    cuts = [s.cut for s in samples]
    targets = build_targets(samples, crop_w, region, focus=focus)
    xs = smooth_path(times, targets, cuts, crop_w, min_x, max_x)
    t2, x2, c2 = with_cut_steps(times, xs, cuts)
    tolerance = 4.0
    keyframes = simplify(t2, x2, c2, tolerance)
    # keep the FFmpeg command a sensible size: relax the tolerance until few enough remain
    while len(keyframes) > MAX_KEYFRAMES and tolerance < 400:
        tolerance *= 1.6
        keyframes = simplify(t2, x2, c2, tolerance)
    return keyframes
