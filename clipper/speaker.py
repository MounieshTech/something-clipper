"""Who is speaking? Voice + mouth matching, on the CPU.

For every face we have a "mouth movement" number per sample, and for the clip we have
the loudness of the audio per sample. A face whose mouth moves in time with the voice
is the speaker (like lip-sync detection, but cheap). Whisper's word times say when
anyone is speaking at all, so mouth movement during silence is ignored.

Rules that keep the result calm:
- a new speaker is taken only after ~0.6 s of consistent evidence, so a quick "yeah"
  from the listener does not move the crop
- short pauses keep the last speaker; after ~1.5 s of silence there is no speaker and the
  caller falls back to the largest face

Everything except `audio_envelope` is pure (no video, no OpenCV).
"""

from __future__ import annotations

import math
import subprocess
from pathlib import Path
from typing import Hashable, Sequence


# --------------------------------------------------------------------------
# Face tracks: the same person keeps the same id from sample to sample
# --------------------------------------------------------------------------
def assign_tracks(samples, src_w: float, max_gap_s: float = 1.0) -> int:
    """Give every Face a `track` id. Greedy nearest-neighbour matching on position.
    A scene cut starts fresh (people may have moved or changed). Returns the track count."""
    next_id = 0
    active: dict[int, tuple[float, float, float, float]] = {}  # id -> (cx, cy, w, last_t)
    for s in samples:
        if s.cut:
            active.clear()
        used: set[int] = set()
        for face in sorted(s.faces, key=lambda f: f.area, reverse=True):
            best, best_d = None, None
            for tid, (cx, cy, w, last_t) in active.items():
                if tid in used or s.t - last_t > max_gap_s:
                    continue
                d = math.hypot(face.cx - cx, face.cy - cy)
                if d <= max(0.15 * src_w, 1.5 * max(face.w, w)) and (best_d is None or d < best_d):
                    best, best_d = tid, d
            if best is None:
                best = next_id
                next_id += 1
            face.track = best
            used.add(best)
            active[best] = (face.cx, face.cy, face.w, s.t)
    return next_id


# --------------------------------------------------------------------------
# When is someone speaking?
# --------------------------------------------------------------------------
def speech_mask(
    times: Sequence[float],
    words: Sequence[dict],
    clip_start: float,
    pad_before: float = 0.1,
    pad_after: float = 0.25,
    merge_gap: float = 0.4,
) -> list[bool]:
    """True where a word is being spoken (times are seconds from the clip start; word
    times are absolute, as in the transcript)."""
    spans = sorted(
        (w["start"] - clip_start - pad_before, w["end"] - clip_start + pad_after)
        for w in words
        if w["end"] - clip_start >= -1.0
    )
    merged: list[list[float]] = []
    for a, b in spans:
        if merged and a - merged[-1][1] <= merge_gap:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    mask: list[bool] = []
    k = 0
    for t in times:
        while k < len(merged) and merged[k][1] < t:
            k += 1
        mask.append(k < len(merged) and merged[k][0] <= t <= merged[k][1])
    return mask


def energy_speech(audio: Sequence[float], ratio: float = 0.25, min_level: float = 0.05) -> list[bool]:
    """Fallback when there are no word times: loud enough compared with the clip's loud parts."""
    if not audio:
        return []
    ordered = sorted(audio)
    loud = ordered[int(0.95 * (len(ordered) - 1))]
    threshold = max(min_level, ratio * loud)
    return [a >= threshold for a in audio]


def audio_envelope(video: Path, start: float, end: float, fps: float = 8.0, sr: int = 8000) -> list[float]:
    """Loudness (RMS) of the audio, one value per analysis sample, scaled so the loud parts
    are about 1. Empty list if the video has no audio."""
    import numpy as np

    duration = max(0.0, end - start)
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
         "-i", str(video), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1"],
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout:
        return []
    x = np.frombuffer(proc.stdout, dtype=np.float32)
    hop = sr / fps
    env: list[float] = []
    for i in range(int(duration * fps)):
        c = i * hop
        seg = x[max(0, int(c - hop / 2)): int(c + hop / 2)]
        env.append(float(np.sqrt(np.mean(seg**2))) if seg.size else 0.0)
    if not env:
        return []
    scale = max(1e-4, float(np.percentile(env, 95)))
    return [min(3.0, v / scale) for v in env]


# --------------------------------------------------------------------------
# Who is it?
# --------------------------------------------------------------------------
def _pearson(x: Sequence[float], y: Sequence[float]) -> float:
    n = len(x)
    if n < 4:
        return 0.0
    mx, my = sum(x) / n, sum(y) / n
    sx = sum((a - mx) ** 2 for a in x)
    sy = sum((b - my) ** 2 for b in y)
    if sx < 1e-9 or sy < 1e-9:
        return 0.0
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sx * sy)


def pick_speakers(
    signals: dict[Hashable, Sequence[float]],
    audio: Sequence[float],
    speech: Sequence[bool],
    fps: float = 8.0,
    window_s: float = 2.0,
    min_corr: float = 0.15,
    min_mouth: float = 0.8,
    min_switch_s: float = 0.6,
    hold_silence_s: float = 1.5,
) -> list[Hashable | None]:
    """For every sample, the key (face track, or "L"/"R" panel) of the person speaking, or
    None when nobody is.

    signals: key -> mouth movement per sample (0 where that face is not visible).
    """
    n = len(audio)
    if n == 0:
        return []
    half = max(1, int(round(window_s * fps / 2)))
    hold = int(round(hold_silence_s * fps))
    min_switch = max(1, int(round(min_switch_s * fps)))
    keys = list(signals)

    # "someone is talking": speech now, or within the last `hold` samples (a breath, a pause)
    active = [False] * n
    since = hold + 1
    for i in range(n):
        since = 0 if speech[i] else since + 1
        active[i] = since <= hold

    raw: list[Hashable | None] = [None] * n
    for i in range(n):
        if not active[i] or not keys:
            continue
        lo, hi = max(0, i - half), min(n, i + half + 1)
        window_audio = audio[lo:hi]
        best, best_corr = None, 0.0
        moving: list[Hashable] = []
        for k in keys:
            m = signals[k][lo:hi]
            if sum(m) / len(m) < min_mouth:
                continue  # this mouth barely moved: cannot be the speaker
            moving.append(k)
            c = _pearson(m, window_audio)
            if c > best_corr:
                best, best_corr = k, c
        if best is not None and best_corr >= min_corr:
            raw[i] = best
        elif len(moving) == 1:
            raw[i] = moving[0]  # only one mouth is moving at all

    out: list[Hashable | None] = []
    current: Hashable | None = None
    candidate: Hashable | None = None
    run = 0
    for i in range(n):
        if not active[i]:
            current, candidate, run = None, None, 0
            out.append(None)
            continue
        want = raw[i]
        if want is None or want == current:
            candidate, run = None, 0
        else:
            run = run + 1 if want == candidate else 1
            candidate = want
            if current is None or run >= min_switch:
                current, candidate, run = want, None, 0
        out.append(current)
    return out


def drop_stale_speakers(samples, max_gap_s: float = 1.0) -> None:
    """A speaker whose face has not been seen for over `max_gap_s` seconds (left the frame,
    the shot changed) no longer counts: the largest visible face is used instead."""
    last_seen: dict[int, float] = {}
    for s in samples:
        for f in s.faces:
            last_seen[f.track] = s.t
        if s.speaker is not None and s.t - last_seen.get(s.speaker, -1e9) > max_gap_s:
            s.speaker = None
