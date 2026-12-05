import json

import pytest

from clipper.config import Settings
from clipper.planner import (
    PlannerError,
    chunk_segments,
    complete_with_fallback,
    extract_json,
    plan_clips,
    validate_clips,
)


def make_segments(n=40, length=5.0):
    return [
        {"id": i, "start": i * length, "end": (i + 1) * length, "text": f"sentence {i}", "words": []}
        for i in range(n)
    ]


def test_extract_json_handles_fences_and_chatter():
    assert extract_json('```json\n{"clips": []}\n```') == {"clips": []}
    assert extract_json('Sure! Here you go: {"clips": [1]} hope that helps') == {"clips": [1]}
    with pytest.raises(PlannerError):
        extract_json("no json here")


def test_validate_maps_ids_to_real_times_and_enforces_bounds():
    segs = make_segments()
    raw = [
        {"start_segment": 2, "end_segment": 7, "title": "ok", "score": 9},   # 25s
        {"start_segment": 10, "end_segment": 11, "title": "too short", "score": 8},  # 10s
        {"start_segment": 999, "end_segment": 1000, "title": "invented", "score": 10},
        {"start_segment": "x", "end_segment": 3, "title": "garbage"},
    ]
    clips = validate_clips(raw, segs, min_len=20, max_len=60, max_clips=5)
    assert len(clips) == 1
    assert (clips[0].start, clips[0].end) == (10.0, 40.0)


def test_validate_trims_overlong_clip_to_max_len():
    segs = make_segments()
    clips = validate_clips(
        [{"start_segment": 0, "end_segment": 30, "title": "long", "score": 5}],
        segs, min_len=20, max_len=60, max_clips=5,
    )
    assert clips[0].duration <= 60
    assert clips[0].end_segment == 11  # 12 segments * 5s = 60s


def test_validate_drops_overlaps_keeping_best_score():
    segs = make_segments()
    raw = [
        {"start_segment": 0, "end_segment": 5, "title": "a", "score": 6},
        {"start_segment": 3, "end_segment": 9, "title": "b", "score": 9},
        {"start_segment": 20, "end_segment": 26, "title": "c", "score": 5},
    ]
    clips = validate_clips(raw, segs, min_len=20, max_len=60, max_clips=5)
    assert [c.title for c in clips] == ["b", "c"]


def test_validate_respects_max_clips():
    segs = make_segments(200)
    raw = [{"start_segment": i * 10, "end_segment": i * 10 + 5, "title": str(i), "score": i} for i in range(15)]
    assert len(validate_clips(raw, segs, 20, 60, max_clips=3)) == 3


def test_chunking_splits_long_transcripts():
    segs = make_segments(100)
    chunks = chunk_segments(segs, max_chars=500)
    assert len(chunks) > 1
    assert sum(len(c) for c in chunks) == 100


def test_fallback_moves_to_next_model_after_failures():
    calls = []

    def complete(model, messages):
        calls.append(model)
        if model == "bad":
            raise PlannerError("HTTP 429")
        return json.dumps({"clips": []})

    result = complete_with_fallback(["bad", "good"], [], complete, attempts_per_model=2, sleep=lambda s: None)
    assert result == {"clips": []}
    assert calls == ["bad", "bad", "good"]


def test_fallback_raises_when_everything_fails():
    def complete(model, messages):
        raise PlannerError("HTTP 500")

    with pytest.raises(PlannerError):
        complete_with_fallback(["a", "b"], [], complete, attempts_per_model=1, sleep=lambda s: None)


def test_plan_clips_end_to_end_with_fake_model():
    segs = make_segments()
    reply = json.dumps({"clips": [{"start_segment": 1, "end_segment": 6, "title": "Hook", "reason": "r", "score": 8}]})
    clips = plan_clips(segs, Settings(api_key="k", models=["m"]), complete=lambda m, msgs: reply)
    assert len(clips) == 1 and clips[0].title == "Hook"
