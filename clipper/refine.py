"""Make a chosen moment into a clean clip: whole sentences, no sponsor reads, no dangling
start or end. Pure functions over the transcript's word times (no AI calls here)."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Sequence

END_PUNCT = (".", "?", "!", "…")
SENTENCE_GAP = 0.8  # a pause this long also ends a sentence (for transcripts without punctuation)
LEAD_PAD = 0.15
TAIL_PAD = 0.30

# words that make a clip start in the middle of a thought
CONJUNCTIONS = {"and", "but", "so", "because", "or", "then", "also", "which", "plus", "cause"}
# words that usually point back to something said earlier
BACK_REFERENCES = {"he", "she", "they", "it", "this", "that", "these", "those", "him", "her", "them", "its"}

SPONSOR_RE = re.compile(
    r"\b(sponsored by|use (the )?(code|promo)|promo code|discount code|link in (the|my) (description|bio)|"
    r"brought to you by|like and subscribe|smash (that|the) (like|subscribe)|hit the subscribe)\b", re.I)
INTRO_OUTRO_RE = re.compile(
    r"\b(welcome back to|welcome to (my|the|our) (channel|show|podcast|stream)|thanks for watching|"
    r"see you (in the |on the )?next|before we (get|start|begin)|don't forget to subscribe)\b", re.I)
MIN_WORDS_PER_SECOND = 1.1


def flatten_words(segments: Sequence[dict]) -> list[dict]:
    """Every transcript word with its time, in order."""
    words = [w for seg in segments for w in seg.get("words", [])]
    words.sort(key=lambda w: w["start"])
    return words


def _is_sentence_end(words: Sequence[dict], i: int) -> bool:
    token = words[i]["word"].rstrip("\"')]}")
    if token.endswith(END_PUNCT):
        return True
    if i + 1 >= len(words):
        return True
    return words[i + 1]["start"] - words[i]["end"] >= SENTENCE_GAP


def sentence_bounds(words: Sequence[dict]) -> tuple[list[int], list[int]]:
    """(indexes of words that start a sentence, indexes of words that end one)."""
    ends = [i for i in range(len(words)) if _is_sentence_end(words, i)]
    starts = [0] + [i + 1 for i in ends if i + 1 < len(words)] if words else []
    return starts, ends


def _norm(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


def segment_at(segments: Sequence[dict], t: float) -> int:
    """Id of the transcript segment that contains time t (nearest one if t is in a gap).
    A time exactly on a boundary belongs to the segment that starts there."""
    best, best_d = segments[0]["id"], float("inf")
    for seg in segments:
        if seg["start"] <= t < seg["end"]:
            return seg["id"]
        d = min(abs(seg["start"] - t), abs(seg["end"] - t))
        if d < best_d:
            best, best_d = seg["id"], d
    return best


def snap_clip(
    clip,
    words: Sequence[dict],
    segments: Sequence[dict],
    min_len: float,
    max_len: float,
    exclude: Sequence[tuple[float, float]] | None = None,
    overlaps=None,
):
    """Move the clip's start to the start of a sentence and its end to the end of one.

    Looks up to 8 s earlier / 4 s later for the start, 4 s earlier / 8 s later for the end.
    Falls back to the original edges if the result would be too short, too long, or would
    overlap a moment that is already a clip."""
    if len(words) < 2:
        return clip
    starts, ends = sentence_bounds(words)
    st = lambda i: words[i]["start"]  # noqa: E731
    en = lambda i: words[i]["end"]  # noqa: E731

    # --- start
    near = [i for i in starts if clip.start - 8.0 <= st(i) <= clip.start + 4.0]
    back = [i for i in near if st(i) <= clip.start + 0.3]
    if back:
        s_idx = max(back, key=st)
    elif near:
        s_idx = min(near, key=st)
    else:
        return clip
    # starting on "and/but/so" means we joined a thought half way: take the sentence before
    if _norm(words[s_idx]["word"]) in CONJUNCTIONS:
        earlier = [i for i in starts if i < s_idx and st(s_idx) - st(i) <= 12.0]
        if earlier:
            s_idx = max(earlier)

    # --- end
    near_e = [i for i in ends if clip.end - 4.0 <= en(i) <= clip.end + 8.0 and i >= s_idx]
    forward = [i for i in near_e if en(i) >= clip.end - 0.3]
    if forward:
        e_idx = min(forward, key=en)
    elif near_e:
        e_idx = max(near_e, key=en)
    else:
        return clip

    # --- keep the length in range
    if en(e_idx) - st(s_idx) > max_len:
        fits = [i for i in ends if i >= s_idx and en(i) - st(s_idx) <= max_len]
        if not fits:
            return clip
        e_idx = max(fits)
    if en(e_idx) - st(s_idx) < min_len:
        longer = [i for i in ends if i > e_idx and en(i) - st(s_idx) <= max_len]
        extended = [i for i in longer if en(i) - st(s_idx) >= min_len]
        if not extended:
            return clip
        e_idx = min(extended)

    # pad into the silence around the sentence, but never into a neighbouring word
    lead = LEAD_PAD
    if s_idx > 0:
        lead = min(lead, max(0.0, st(s_idx) - en(s_idx - 1) - 0.03))
    tail = TAIL_PAD
    if e_idx + 1 < len(words):
        tail = min(tail, max(0.0, st(e_idx + 1) - en(e_idx) - 0.03))
    start = max(0.0, st(s_idx) - lead)
    end = en(e_idx) + tail
    if exclude and overlaps and overlaps(start, end, list(exclude)):
        return clip
    if end - start < min_len * 0.9 or end - start > max_len + 1.0:
        return clip
    return replace(
        clip,
        start=start,
        end=end,
        start_segment=segment_at(segments, st(s_idx) + 0.01),
        end_segment=segment_at(segments, en(e_idx) - 0.01),
    )


def assess(clip, words: Sequence[dict], segment_text: str = "") -> tuple[float, str | None, list[str]]:
    """(score penalty, reason to reject or None, warnings) from cheap local rules."""
    inside = [w for w in words if w["end"] > clip.start and w["start"] < clip.end]
    text = " ".join(w["word"] for w in inside) if inside else segment_text
    warnings: list[str] = []
    penalty = 0.0

    if SPONSOR_RE.search(text):
        return 0.0, "sponsor or call-to-action", warnings
    if INTRO_OUTRO_RE.search(text):
        return 0.0, "channel intro/outro or housekeeping", warnings

    if inside:
        speed = len(inside) / max(1.0, clip.end - clip.start)
        if speed < MIN_WORDS_PER_SECOND:
            return 0.0, f"too little speech ({speed:.1f} words/s)", warnings
        first = _norm(inside[0]["word"])
        if first in BACK_REFERENCES:
            penalty += 1.5
            warnings.append(f"starts with '{first}' (may need earlier context)")
        elif first in CONJUNCTIONS:
            penalty += 1.0
            warnings.append(f"starts with '{first}' (joins a thought already underway)")
        if not inside[-1]["word"].rstrip("\"')]}").endswith(END_PUNCT):
            penalty += 1.0
            warnings.append("does not end at a full stop")
    return penalty, None, warnings
