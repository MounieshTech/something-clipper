"""Find subtitles burned into the source picture, so they can be covered.

Burned-in subtitles cannot be removed (the pixels underneath are gone), but they can be
hidden. We look for text that stays in the same band of the frame across the video: that
is a subtitle (or a logo / title card), not scenery.

Text is found with RapidOCR (a small CPU model, no GPU). A band is reported when text
shows up there in enough of the sampled frames.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

# A text box: (x0, y0, x1, y1, confidence), all positions as fractions 0..1 of the frame.
Box = tuple[float, float, float, float, float]

MIN_CONFIDENCE = 0.6
MIN_BOX_HEIGHT, MAX_BOX_HEIGHT = 0.012, 0.15
MIN_BOX_WIDTH = 0.03
BAND = 0.05  # text centred within the same 5% of the height counts as one band
MAX_REGION_AREA = 0.45  # a "subtitle" covering almost the whole frame is not one


@dataclass
class TextRegion:
    x0: float
    y0: float
    x1: float
    y1: float
    share: float  # fraction of sampled frames in which text was found in this band

    def to_dict(self) -> dict:
        return {k: round(v, 3) for k, v in self.__dict__.items()}

    @property
    def area(self) -> float:
        return (self.x1 - self.x0) * (self.y1 - self.y0)


def _percentile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(round(q * (len(ordered) - 1)))))]


def find_text_regions(frames: Sequence[Sequence[Box]], min_share: float = 0.3) -> list[TextRegion]:
    """Bands of the frame where text shows up in at least `min_share` of the frames.

    frames: for each sampled frame, the text boxes found in it. Pure function."""
    n = len(frames)
    if n < 3:
        return []

    bins: dict[int, list[tuple[int, Box]]] = {}
    for idx, boxes in enumerate(frames):
        for b in boxes:
            x0, y0, x1, y1, conf = b
            if conf < MIN_CONFIDENCE or not (MIN_BOX_HEIGHT <= y1 - y0 <= MAX_BOX_HEIGHT) or x1 - x0 < MIN_BOX_WIDTH:
                continue
            bins.setdefault(int(((y0 + y1) / 2) / BAND), []).append((idx, b))

    # neighbouring bins belong to the same band (a caption can sit across a bin edge)
    groups: list[list[int]] = []
    for key in sorted(bins):
        if groups and key - groups[-1][-1] <= 1:
            groups[-1].append(key)
        else:
            groups.append([key])

    regions: list[TextRegion] = []
    for keys in groups:
        entries = [e for k in keys for e in bins[k]]
        share = len({idx for idx, _ in entries}) / n
        if share < min_share:
            continue
        boxes = [b for _, b in entries]
        region = TextRegion(
            x0=max(0.0, _percentile([b[0] for b in boxes], 0.05) - 0.02),
            y0=max(0.0, _percentile([b[1] for b in boxes], 0.05) - 0.015),
            x1=min(1.0, _percentile([b[2] for b in boxes], 0.95) + 0.02),
            y1=min(1.0, _percentile([b[3] for b in boxes], 0.95) + 0.015),
            share=share,
        )
        centre = (region.y0 + region.y1) / 2
        # subtitles sit near the bottom (or top) edge; text in the middle is usually part of the scene
        if region.area <= MAX_REGION_AREA and (centre >= 0.55 or centre <= 0.2):
            regions.append(region)
    return sorted(regions, key=lambda r: r.share, reverse=True)


def boxes_from_ocr(result, width: int, height: int) -> list[Box]:
    """Convert RapidOCR output ([[4 corner points], text, confidence], ...) to fractional boxes."""
    boxes: list[Box] = []
    for item in result or []:
        try:
            points, conf = item[0], float(item[2])
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
        except (IndexError, TypeError, ValueError):
            continue
        boxes.append(tuple(float(v) for v in (min(xs) / width, min(ys) / height, max(xs) / width, max(ys) / height, conf)))
    return boxes


def sample_frames(video: Path, duration: float, count: int = 30, width: int = 540):
    """`count` frames spread over the middle 90% of the video, shrunk to `width` pixels wide."""
    import cv2

    cap = cv2.VideoCapture(str(video))
    frames = []
    try:
        total = duration if duration > 0 else (cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30.0))
        for i in range(count):
            t = total * (0.05 + 0.9 * (i + 0.5) / count)
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
            ok, frame = cap.read()
            if not ok:
                continue
            h, w = frame.shape[:2]
            frames.append(cv2.resize(frame, (width, int(round(h * width / w))), interpolation=cv2.INTER_AREA))
    finally:
        cap.release()
    return frames


def _default_engine() -> Callable:
    """Text detection only (no reading): returns [[points, text, score], ...] per frame.
    Uses the current `rapidocr` package, or the older `rapidocr_onnxruntime` if that is what is installed."""
    try:
        from rapidocr import RapidOCR

        ocr = RapidOCR()

        def run(img):
            r = ocr(img, use_rec=False, use_cls=False)
            if r is None or getattr(r, "boxes", None) is None:
                return []
            return [[b, "", s] for b, s in zip(r.boxes, r.scores)]

        return run
    except ImportError:
        from rapidocr_onnxruntime import RapidOCR as OldOCR

        old = OldOCR()
        return lambda img: old(img, use_det=True, use_cls=False, use_rec=False)[0]


def detect_burned_in(
    video: Path,
    duration: float,
    count: int = 30,
    min_share: float = 0.3,
    engine: Callable | None = None,
    progress: Callable[[str], None] | None = None,
) -> list[TextRegion]:
    """Regions of the picture that hold subtitles (or other text that stays put).

    Raises ImportError if RapidOCR is not installed. `engine` is for tests."""
    if engine is None:
        engine = _default_engine()
    if progress:
        progress("Checking for burned-in subtitles")
    per_frame: list[list[Box]] = []
    for frame in sample_frames(video, duration, count):
        h, w = frame.shape[:2]
        per_frame.append(boxes_from_ocr(engine(frame), w, h))
    return find_text_regions(per_frame, min_share)


def cover_filters(regions: Sequence[TextRegion], src_w: int, src_h: int, strength: float = 1.0) -> str:
    """ffmpeg filter text (ending in a comma) that darkens each region; "" if none."""
    parts = []
    for r in regions:
        x, y = int(r.x0 * src_w), int(r.y0 * src_h)
        w, h = int((r.x1 - r.x0) * src_w), int((r.y1 - r.y0) * src_h)
        if w > 1 and h > 1:
            parts.append(f"drawbox=x={x}:y={y}:w={w}:h={h}:color=black@{strength}:t=fill,")
    return "".join(parts)
