"""Windows, automatic clip count, no repeats, sentence snapping, local rules and review."""

import json
import re

import pytest

from clipper.config import Settings
from clipper.planner import (
    Clip,
    PlannerError,
    auto_clip_count,
    make_windows,
    plan_clips,
    remove_used,
    review_clips,
    validate_clips,
)
from clipper.refine import assess, flatten_words, snap_clip


def make_transcript(minutes=30.0, seg_len=5.0, words_per_seg=8):
    """One sentence per segment, so sentence edges and segment edges line up."""
    n = int(minutes * 60 / seg_len)
    segs = []
    for i in range(n):
        start = i * seg_len
        step = seg_len / words_per_seg
        words = [{"start": start + k * step, "end": start + (k + 1) * step - 0.05, "word": f"w{i}x{k}"}
                 for k in range(words_per_seg)]
        words[-1]["word"] += "."
        segs.append({"id": i, "start": start, "end": start + seg_len, "text": " ".join(w["word"] for w in words),
                     "words": words})
    return segs


SEGS = make_transcript()
SETTINGS = Settings(api_key="k", models=["pick"], review_models=["rev"])


def fake_model(prompts=None, score=8, per_window=2, review_overall=8):
    """Picks the first `per_window` 6-segment runs (30 s) that start 4 segments into each window."""
    def complete(model, messages):
        system, user = messages[0]["content"], messages[1]["content"]
        if prompts is not None and "strict editor reviewing" not in system:
            prompts.append((model, user))  # only what the picking model sees
        if "strict editor reviewing" in system:
            n = len(re.findall(r"### Candidate (\d+)", user))
            return json.dumps({"reviews": [{"id": i, "standalone": review_overall, "hook": review_overall,
                                            "ending": review_overall, "overall": review_overall,
                                            "verdict": "keep", "fix": None, "note": "ok"} for i in range(n)]})
        ids = [int(x) for x in re.findall(r"^\[(\d+)\]", user, re.M)]
        clips = []
        for k in range(per_window):
            a = 4 + k * 20
            if a + 5 < len(ids):
                clips.append({"start_segment": ids[a], "end_segment": ids[a + 5], "title": f"clip {ids[a]}",
                              "reason": "r", "score": score})
        return json.dumps({"clips": clips})
    return complete


# --------------------------------------------------------------------------
# Windows, counts, used material
# --------------------------------------------------------------------------
def test_windows_cover_the_whole_video():
    wins = make_windows(SEGS)
    assert 5 <= len(wins) <= 7
    covered = {s["id"] for w in wins for s in w.segments}
    assert covered == {s["id"] for s in SEGS}
    assert wins[1].segments[0]["id"] <= wins[0].segments[-1]["id"]  # small overlap


def test_tiny_last_window_is_merged_into_the_previous_one():
    segs = make_transcript(minutes=6.5)  # 6 min + 30 s tail
    wins = make_windows(segs)
    assert len(wins) == 1


def test_auto_clip_count():
    assert auto_clip_count(10 * 60) == 3
    assert auto_clip_count(30 * 60) == 8
    assert auto_clip_count(3 * 3600) == 20


def test_remove_used_drops_segments_inside_used_ranges():
    left = remove_used(SEGS, [(0.0, 60.0)])
    assert left[0]["id"] == 12 and len(left) == len(SEGS) - 12
    assert remove_used(SEGS, None) == list(SEGS)


def test_validate_skips_ranges_that_run_over_used_material():
    visible = {s["id"] for s in remove_used(SEGS, [(50.0, 80.0)])}
    raw = [{"start_segment": 5, "end_segment": 20, "title": "spans a hole", "score": 9},
           {"start_segment": 30, "end_segment": 36, "title": "fine", "score": 7}]
    out = validate_clips(raw, SEGS, 20, 60, 5, visible_ids=visible)
    assert [c.title for c in out] == ["fine"]


# --------------------------------------------------------------------------
# The 30-minute problem
# --------------------------------------------------------------------------
def test_equal_scores_still_give_clips_from_across_the_video():
    clips = plan_clips(SEGS, SETTINGS, complete=fake_model(score=8, review_overall=8))
    assert len({int(c.start // 360) for c in clips}) >= 5


def test_a_30_minute_video_gives_more_than_five_clips_from_across_the_video():
    clips = plan_clips(SEGS, SETTINGS, complete=fake_model())
    assert len(clips) == 8  # automatic: about one per 4 minutes
    spread = {int(c.start // 360) for c in clips}
    assert len(spread) >= 5  # clips come from at least five different 6-minute parts


def test_the_count_can_still_be_set_by_hand():
    assert len(plan_clips(SEGS, SETTINGS, complete=fake_model(), max_clips=3)) == 3
    assert 10 <= len(plan_clips(SEGS, SETTINGS, complete=fake_model(), max_clips=12)) <= 12


def test_small_max_clips_groups_windows_and_limits_searches():
    from clipper.planner import Window

    wins = make_windows(SEGS)
    assert len(wins) >= 5
    topic_wins = [Window(w.segments, f"Topic {i}", f"Summary {i}", count=3) for i, w in enumerate(wins, 1)]
    prompts = []
    system_prompts = []

    def spy(model, messages):
        if "strict editor reviewing" not in messages[0]["content"]:
            system_prompts.append(messages[0]["content"])
        return fake_model(prompts)(model, messages)

    clips = plan_clips(SEGS, SETTINGS, complete=spy, windows=topic_wins, max_clips=2)
    assert len(clips) == 2
    assert len(prompts) == 2  # searched 2 grouped parts, not 5-6 separate parts
    assert all("at most 2 clips" in s for s in system_prompts)

    prompts_one = []
    clips_one = plan_clips(SEGS, SETTINGS, complete=fake_model(prompts_one), windows=topic_wins, max_clips=1)
    assert len(clips_one) == 1
    assert len(prompts_one) == 1


def test_second_round_never_repeats_and_the_model_never_sees_used_material():
    first = plan_clips(SEGS, SETTINGS, complete=fake_model())
    used = [(c.start, c.end) for c in first]
    prompts = []
    second = plan_clips(SEGS, SETTINGS, complete=fake_model(prompts), exclude=used)
    assert second, "there is plenty of the video left"
    for c in second:
        assert not any(c.start < b - 1 and c.end > a + 1 for a, b in used)
    seen_ids = {int(x) for _, user in prompts for x in re.findall(r"^\[(\d+)\]", user, re.M)}
    used_ids = {s["id"] for s in SEGS if any(a - 0.5 <= (s["start"] + s["end"]) / 2 <= b + 0.5 for a, b in used)}
    assert not (seen_ids & used_ids)


def test_rounds_keep_finding_clips_until_the_video_is_used_up():
    used, total = [], 0
    for _ in range(6):
        clips = plan_clips(make_transcript(minutes=12), SETTINGS, complete=fake_model(), exclude=used or None)
        if not clips:
            break
        used += [(c.start, c.end) for c in clips]
        total += len(clips)
    assert total >= 3 and len(used) == total


def test_quality_bar_drops_weak_clips():
    assert plan_clips(SEGS, SETTINGS, complete=fake_model(score=5, review_overall=5)) == []
    assert plan_clips(SEGS, SETTINGS, complete=fake_model(score=5, review_overall=5), min_score=4)


def test_a_window_that_fails_does_not_stop_the_others():
    calls = {"n": 0}
    good = fake_model()

    def flaky(model, messages):
        calls["n"] += 1
        if "strict editor" not in messages[0]["content"] and calls["n"] <= 4:  # first window: all models fail
            raise PlannerError("429")
        return good(model, messages)

    assert plan_clips(SEGS, SETTINGS, complete=flaky)


def test_all_windows_failing_raises():
    def down(model, messages):
        raise PlannerError("HTTP 500")

    with pytest.raises(PlannerError):
        plan_clips(SEGS, SETTINGS, complete=down)


# --------------------------------------------------------------------------
# Review
# --------------------------------------------------------------------------
def clip_at(a, b, score=8.0, title="c"):
    segs = SEGS
    return Clip(start=segs[a]["start"], end=segs[b]["end"], start_segment=a, end_segment=b,
                title=title, reason="", score=score)


def reviewer(reply):
    return lambda model, messages: json.dumps(reply)


def test_review_can_drop_a_clip_and_rescore_the_rest():
    clips = [clip_at(10, 15, title="keep"), clip_at(30, 35, title="drop")]
    reply = {"reviews": [
        {"id": 0, "standalone": 9, "hook": 9, "ending": 9, "overall": 9, "verdict": "keep", "note": "great"},
        {"id": 1, "standalone": 2, "hook": 3, "ending": 4, "overall": 2, "verdict": "drop", "note": "needs context"},
    ]}
    out = review_clips(clips, SEGS, ["r"], reviewer(reply), 20, 60)
    assert [c.title for c in out] == ["keep"] and out[0].score == 9.0 and out[0].review == "great"


def test_review_failure_keeps_the_clips_unreviewed():
    def down(model, messages):
        raise PlannerError("HTTP 429")

    clips = [clip_at(10, 15)]
    assert review_clips(clips, SEGS, ["r"], down, 20, 60, ) == clips


def test_review_garbage_keeps_the_clips():
    clips = [clip_at(10, 15)]
    assert review_clips(clips, SEGS, ["r"], reviewer({"reviews": "nonsense"}), 20, 60) == clips


def test_review_fix_nudges_the_edges_but_cannot_pick_a_different_clip():
    clips = [clip_at(10, 15)]
    nudge = {"reviews": [{"id": 0, "overall": 8, "verdict": "keep", "fix": {"start_segment": 9, "end_segment": 16}}]}
    out = review_clips(clips, SEGS, ["r"], reviewer(nudge), 20, 60)
    assert (out[0].start_segment, out[0].end_segment) == (9, 16)
    jump = {"reviews": [{"id": 0, "overall": 8, "verdict": "keep", "fix": {"start_segment": 100, "end_segment": 106}}]}
    out = review_clips(clips, SEGS, ["r"], reviewer(jump), 20, 60)
    assert (out[0].start_segment, out[0].end_segment) == (10, 15)


def test_review_uses_the_review_models_not_the_picking_models():
    seen = []

    def spy(model, messages):
        seen.append((model, "strict editor" in messages[0]["content"]))
        return fake_model()(model, messages)

    plan_clips(SEGS, SETTINGS, complete=spy)
    assert {m for m, is_review in seen if is_review} == {"rev"}
    assert {m for m, is_review in seen if not is_review} == {"pick"}


def test_review_models_default_to_the_picking_models_reversed():
    seen = []

    def spy(model, messages):
        seen.append((model, "strict editor" in messages[0]["content"]))
        return fake_model()(model, messages)

    plan_clips(SEGS, Settings(api_key="k", models=["a", "b"]), complete=spy)
    assert [m for m, r in seen if r][0] == "b"


# --------------------------------------------------------------------------
# Sentence snapping and local rules
# --------------------------------------------------------------------------
def test_snap_moves_edges_to_whole_sentences():
    words = flatten_words(SEGS)
    c = Clip(start=SEGS[10]["start"] + 2.0, end=SEGS[16]["end"] - 1.5, start_segment=10, end_segment=16,
             title="t", reason="", score=8)  # starts and ends mid-sentence
    out = snap_clip(c, words, SEGS, 20, 60)
    # sentence edges, with padding only into the (tiny) silence around them
    assert SEGS[10]["start"] - 0.15 <= out.start <= SEGS[10]["start"]
    assert SEGS[16]["end"] - 0.06 <= out.end <= SEGS[16]["end"]
    assert (out.start_segment, out.end_segment) == (10, 16)


def test_snap_leaves_clips_alone_when_it_cannot_help():
    c = clip_at(10, 15)  # 30 s
    assert snap_clip(c, flatten_words(SEGS), SEGS, 20, 10) == c  # nothing fits a 10 s limit
    assert snap_clip(c, [], SEGS, 20, 60) == c  # no word times: nothing to snap to


def test_snap_extends_a_clip_that_is_too_short_to_the_next_sentence_end():
    c = clip_at(10, 12)  # 15 s, minimum is 20
    out = snap_clip(c, flatten_words(SEGS), SEGS, 20, 60)
    assert out.duration >= 20 * 0.9 and out.end_segment >= 13


def test_snap_never_runs_into_used_material():
    from clipper.planner import overlaps_any

    words = flatten_words(SEGS)
    c = Clip(start=SEGS[10]["start"] + 2.0, end=SEGS[16]["end"] - 1.5, start_segment=10, end_segment=16,
             title="t", reason="", score=8)
    used = [(0.0, SEGS[10]["start"] + 1.0)]  # snapping the start backwards would touch this
    out = snap_clip(c, words, SEGS, 20, 60, exclude=used, overlaps=overlaps_any)
    assert out.start >= SEGS[10]["start"] - 0.2 or out == c


def test_snap_will_not_start_on_a_conjunction():
    segs = make_transcript(minutes=3)
    segs[11]["words"][0]["word"] = "And"
    words = flatten_words(segs)
    c = Clip(start=segs[11]["start"], end=segs[16]["end"], start_segment=11, end_segment=16, title="t",
             reason="", score=8)
    out = snap_clip(c, words, segs, 20, 60)
    assert out.start < segs[11]["start"] - 1.0  # took the sentence before


def test_assess_rejects_sponsor_reads_and_intros():
    words = flatten_words(SEGS)
    c = clip_at(10, 15)
    sponsor = [dict(w) for w in words]
    for w in sponsor:
        if w["start"] >= c.start and w["word"].startswith("w10x1"):
            w["word"] = "sponsored"
        if w["start"] >= c.start and w["word"].startswith("w10x2"):
            w["word"] = "by"
    assert assess(c, sponsor)[1] == "sponsor or call-to-action"
    assert assess(clip_at(10, 15), words)[1] is None


def test_assess_rejects_clips_with_little_speech():
    sparse = make_transcript(words_per_seg=2)
    assert "too little speech" in assess(clip_at(10, 15), flatten_words(sparse))[1]


def test_assess_penalises_a_back_reference_start_and_an_unfinished_end():
    segs = make_transcript()
    segs[10]["words"][0]["word"] = "That"
    segs[15]["words"][-1]["word"] = "and"
    pen, reject, warns = assess(clip_at(10, 15), flatten_words(segs))
    assert reject is None and pen == pytest.approx(2.5) and len(warns) == 2


def test_penalties_reduce_the_final_score():
    segs = make_transcript()
    for i in range(0, len(segs), 1):
        segs[i]["words"][0]["word"] = "It"  # every sentence starts with a back-reference
    out = plan_clips(segs, SETTINGS, complete=fake_model(score=7, review_overall=7), min_score=6.0)
    assert out == []  # 7 - 1.5 = 5.5 < 6
    out = plan_clips(segs, SETTINGS, complete=fake_model(score=8, review_overall=8), min_score=6.0)
    assert out and all(c.score == 6.5 and c.warnings for c in out)
