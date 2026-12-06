"""Look at the video once and record what is on screen, so planning can be done
by pure functions (easy to test, and reusable by a future backend).

Per sample (about 8 per second): faces (YuNet, CPU), where the motion is, whether
a scene cut happened, how much each mouth moved, and whether a vertical seam
splits the frame in two (video-call layout).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

MODEL_PATH = Path(__file__).parent / "models" / "face_detection_yunet_2023mar.onnx"
ANALYSIS_WIDTH = 640  # frames are shrunk to this width for analysis; results are scaled back


@dataclass
class Face:
    cx: float
    cy: float
    w: float
    h: float
    score: float
    mouth: float = 0.0  # frame-to-frame change around the mouth (speaking proxy)
    track: int = -1  # same person keeps the same id between samples (see speaker.assign_tracks)

    @property
    def area(self) -> float:
        return self.w * self.h


@dataclass
class Sample:
    t: float  # seconds from the start of the clip
    faces: list[Face] = field(default_factory=list)
    motion_x: float | None = None  # x of the main movement, source pixels
    motion_energy: float = 0.0
    cut: bool = False  # scene cut between the previous sample and this one
    seam: float = 0.0  # strength of a vertical divider near the middle (video call)
    audio: float = 0.0  # loudness of the audio, about 1 for the loud parts
    speech: bool = False  # someone is speaking (from the transcript's word times)
    speaker: int | None = None  # track id of the face that is speaking, None if nobody


@dataclass
class Analysis:
    src_w: int
    src_h: int
    duration: float
    samples: list[Sample]


def _make_detector(width: int, height: int, score_threshold: float = 0.6):
    import cv2

    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Face model missing: {MODEL_PATH}")
    return cv2.FaceDetectorYN.create(str(MODEL_PATH), "", (width, height), score_threshold, 0.3, 20)


def seam_strength(gray) -> float:
    """How much the picture looks split down the middle by a straight vertical line.

    Averages the horizontal brightness jump of every column over all rows. A divider or
    a gap between two call windows makes one column near the centre stand far above the
    typical column; a normal scene does not."""
    import numpy as np

    h, w = gray.shape
    col_jump = np.abs(np.diff(gray.astype(np.float32), axis=1)).mean(axis=0)  # w-1 values
    lo, hi = int(w * 0.44), int(w * 0.56)
    centre_peak = float(col_jump[lo:hi].max())
    typical = float(np.median(col_jump)) + 1.0
    return centre_peak / typical if centre_peak > 10.0 else 0.0


def _motion(prev_gray, gray, scale: float):
    """(x in source px or None, energy 0..255) of where pixels changed between two frames."""
    import cv2
    import numpy as np

    diff = cv2.absdiff(prev_gray, gray)
    diff = cv2.GaussianBlur(diff, (9, 9), 0)
    mask = (diff > 25).astype(np.float32)
    energy = float(mask.mean())
    if energy < 0.004:  # almost nothing moved
        return None, energy
    col = mask.sum(axis=0)
    xs = np.arange(col.size, dtype=np.float32)
    return float((col * xs).sum() / col.sum()) / scale, energy


def _mouth_motion(prev_gray, gray, landmarks, scale_to_small: float) -> float:
    """Mean pixel change in a small box around the mouth between two frames."""
    import numpy as np

    rx, ry, lx, ly = landmarks  # right/left mouth corners, in small-frame coordinates
    cx, cy = (rx + lx) / 2, (ry + ly) / 2
    half_w = max(6.0, abs(lx - rx) * 0.75)
    half_h = half_w * 0.7
    h, w = gray.shape
    x0, x1 = int(max(0, cx - half_w)), int(min(w, cx + half_w))
    y0, y1 = int(max(0, cy - half_h)), int(min(h, cy + half_h))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return 0.0
    a = prev_gray[y0:y1, x0:x1].astype(np.float32)
    b = gray[y0:y1, x0:x1].astype(np.float32)
    return float(np.abs(a - b).mean())


def analyze(
    video: Path, start: float, end: float, fps: float = 8.0, cut_threshold: float = 38.0,
    words: list[dict] | None = None,
) -> Analysis:
    """Sample [start, end] of the video and describe each sample.

    `words` (transcript words with absolute times) tell us when someone is speaking; with
    them and the audio, each sample also gets the face track that is speaking."""
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video}")
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    scale = ANALYSIS_WIDTH / src_w if src_w > ANALYSIS_WIDTH else 1.0
    sw, sh = int(round(src_w * scale)), int(round(src_h * scale))
    detector = _make_detector(sw, sh)
    duration = max(0.0, end - start)

    samples: list[Sample] = []
    prev_gray = None
    prev_thumb = None
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)  # one seek; everything after is sequential
    try:
        frame_no = 0  # frames consumed since `start`
        t = 0.0
        while t < duration:
            target = int(round(t * src_fps))
            ok = True
            while frame_no < target and ok:  # skip cheaply: grab() does not decode to pixels
                ok = cap.grab()
                frame_no += 1
            if not ok:
                break
            ok, frame = cap.read()
            frame_no += 1
            if not ok:
                break
            small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA) if scale != 1.0 else frame
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            thumb = cv2.resize(gray, (32, 18), interpolation=cv2.INTER_AREA).astype(np.float32)

            sample = Sample(t=round(t, 3))
            if prev_thumb is not None and float(np.abs(thumb - prev_thumb).mean()) > cut_threshold:
                sample.cut = True
            sample.seam = seam_strength(gray)

            detector.setInputSize((sw, sh))
            _, found = detector.detect(small)
            for row in (found if found is not None else []):
                x, y, w, h = (float(v) for v in row[:4])
                landmarks = tuple(float(v) for v in row[10:14])
                mouth = 0.0
                if prev_gray is not None and not sample.cut:
                    mouth = _mouth_motion(prev_gray, gray, landmarks, scale)
                sample.faces.append(
                    Face(cx=(x + w / 2) / scale, cy=(y + h / 2) / scale, w=w / scale, h=h / scale,
                         score=float(row[14]), mouth=mouth)
                )

            if prev_gray is not None and not sample.cut:
                sample.motion_x, sample.motion_energy = _motion(prev_gray, gray, scale)

            samples.append(sample)
            prev_gray, prev_thumb = gray, thumb
            t += 1.0 / fps
    finally:
        cap.release()
    attach_speakers(samples, src_w, video, start, end, fps, words)
    return Analysis(src_w=src_w, src_h=src_h, duration=duration, samples=samples)


def attach_speakers(
    samples: list[Sample], src_w: float, video: Path, start: float, end: float, fps: float,
    words: list[dict] | None,
) -> None:
    """Fill in face tracks, audio loudness, speech flags and the speaking track per sample."""
    from clipper.speaker import (
        assign_tracks, audio_envelope, drop_stale_speakers, energy_speech, pick_speakers, speech_mask,
    )

    track_count = assign_tracks(samples, src_w)
    env = audio_envelope(video, start, end, fps)
    if not env or not samples:
        return  # no audio: nobody is "speaking"; the caller falls back to the largest face
    for i, s in enumerate(samples):
        s.audio = env[i] if i < len(env) else 0.0
    times = [s.t for s in samples]
    speech = speech_mask(times, words, start) if words else energy_speech([s.audio for s in samples])
    for s, flag in zip(samples, speech):
        s.speech = flag
    if track_count == 0:
        return
    signals = {tid: [0.0] * len(samples) for tid in range(track_count)}
    for i, s in enumerate(samples):
        for f in s.faces:
            signals[f.track][i] = max(signals[f.track][i], f.mouth)
    for s, who in zip(samples, pick_speakers(signals, [s.audio for s in samples], speech, fps)):
        s.speaker = who
    drop_stale_speakers(samples)
