import json

from clipper.config import Settings
from clipper.overview import (
    Overview, analyze_video, fallback_overview, fix_topics, topic_windows, load_overview, save_overview,
)
from clipper.models_cmd import free_models, is_free
from clipper.planner import plan_clips


def segs(n=60, step=10.0):
    return [{"id": i, "start": i * step, "end": i * step + step, "text": f"Sentence {i} is here.",
             "words": [{"start": i * step, "end": i * step + step - 0.5, "word": f"w{i}."}] * 1} for i in range(n)]


def test_fix_topics_fills_gaps_and_covers_everything():
    s = segs()  # 600 s
    raw = [{"title": "A", "start_segment": 5, "end_segment": 20}, {"title": "B", "start_segment": 30, "end_segment": 50},
           {"title": "bad", "start_segment": 999, "end_segment": 1000}]
    t = fix_topics(raw, s)
    assert t[0].start_segment == 0 and t[-1].end_segment == 59
    for a, b in zip(t, t[1:]):
        assert b.start_segment == a.end_segment + 1


def test_short_topics_merge_and_long_topics_split():
    s = segs(120)  # 1200 s
    raw = [{"title": "tiny", "start_segment": 0, "end_segment": 2}, {"title": "huge", "start_segment": 3, "end_segment": 119}]
    t = fix_topics(raw, s)
    assert all(x.duration >= 60 for x in t) and all(x.duration <= 520 for x in t)
    assert t[0].start_segment == 0 and t[-1].end_segment == 119


def test_garbage_topics_still_cover_video():
    t = fix_topics("nonsense", segs(10))
    assert len(t) == 1 and t[0].end_segment == 9


def reply(text):
    return lambda model, msgs: text


def test_analyze_video_and_windows():
    s = segs()
    data = {"summary": "About gym.", "main_message": "Practice.",
            "topics": [{"title": "One", "summary": "x", "start_segment": 0, "end_segment": 29},
                       {"title": "Two", "summary": "y", "start_segment": 30, "end_segment": 59}],
            "hooks": [{"segment": 4, "why": "bold"}, {"segment": 999, "why": "bad id"}]}
    ov = analyze_video(s, Settings(api_key="k"), complete=reply(json.dumps(data)))
    assert ov.summary == "About gym." and len(ov.topics) == 2
    assert [h["segment"] for h in ov.hooks] == [4] and ov.hooks[0]["text"].startswith("Sentence 4")
    wins = topic_windows(ov, s)
    assert len(wins) == 2 and wins[0].title == "One" and wins[0].count in (1, 2, 3)
    assert wins[1].segments[0]["id"] == 28  # overlap with the previous topic
    assert "Video summary" in ov.context_text()


def test_analysis_uses_its_own_models():
    seen = []

    def complete(model, msgs):
        seen.append(model)
        return json.dumps({"summary": "s", "topics": []})

    analyze_video(segs(), Settings(api_key="k", models=["pick"], analysis_models=["big"]), complete=complete)
    assert seen == ["big"]


def test_roundtrip_and_fallback(tmp_path):
    ov = fallback_overview(segs())
    assert len(ov.topics) == 2 and ov.topics[-1].end_segment == 59
    save_overview(ov, tmp_path / "a.json")
    assert load_overview(tmp_path / "a.json").to_dict() == ov.to_dict()


def test_plan_clips_uses_topic_windows_and_counts():
    s = segs()
    ov = fallback_overview(s)
    prompts = []

    def complete(model, msgs):
        prompts.append(msgs[1]["content"])
        return json.dumps({"clips": []})

    plan_clips(s, Settings(api_key="k"), windows=topic_windows(ov, s), review=False, complete=complete)
    assert len(prompts) == 2 and "This part of the video: Part 1" in prompts[0]


def test_free_model_filter():
    models = [
        {"id": "a/b:free", "context_length": 8000, "pricing": {"prompt": "0", "completion": "0"}},
        {"id": "c/d", "context_length": 100000, "pricing": {"prompt": "0.001", "completion": "0.002"}},
        {"id": "e/f", "context_length": 128000, "pricing": {"prompt": "0", "completion": "0"}},
    ]
    assert not is_free(models[1])
    assert [m["id"] for m in free_models(models)] == ["e/f", "a/b:free"]
