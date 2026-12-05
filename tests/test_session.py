"""More-clips rounds, cleanup safety, and the question loop."""

import shutil
import subprocess
from pathlib import Path

import pytest

from clipper.cli import run_session
from clipper.config import Settings
from clipper.pipeline import ClipSession, NoClipsFound, PipelineOptions
from clipper.planner import Clip, PlannerError, build_messages, overlaps_any, validate_clips

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


# --------------------------------------------------------------------------
# Planner: skipping moments that were already used
# --------------------------------------------------------------------------
def segs(n=40, length=5.0):
    return [{"id": i, "start": i * length, "end": (i + 1) * length, "text": f"s{i}", "words": []} for i in range(n)]


def test_overlaps_any():
    assert overlaps_any(10, 40, [(30, 60)])
    assert not overlaps_any(10, 40, [(40, 60)])  # touching is fine
    assert not overlaps_any(10, 40, [(39.5, 60)])  # within the 1s tolerance
    assert not overlaps_any(10, 40, [])


def test_validate_clips_drops_candidates_overlapping_used_ranges():
    raw = [
        {"start_segment": 0, "end_segment": 5, "title": "used", "score": 9},      # 0-30s
        {"start_segment": 8, "end_segment": 13, "title": "fresh", "score": 5},    # 40-70s
    ]
    clips = validate_clips(raw, segs(), 20, 60, 5, exclude=[(0.0, 30.0)])
    assert [c.title for c in clips] == ["fresh"]


def test_prompt_lists_already_used_ranges():
    msgs = build_messages(segs(4), 20, 60, 5, exclude=[(0.0, 30.0), (100.0, 150.0)])
    assert "0s-30s" in msgs[1]["content"] and "100s-150s" in msgs[1]["content"]
    assert "already" not in build_messages(segs(4), 20, 60, 5)[1]["content"]


# --------------------------------------------------------------------------
# ClipSession with real FFmpeg on a small synthetic video
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def wide_video(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("media") / "wide.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=12",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=12", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(path)],
        check=True,
    )
    return path


def clip(start, end, title="t"):
    return Clip(start=start, end=end, start_segment=0, end_segment=1, title=title, reason="", score=5)


@pytest.fixture
def fakes(monkeypatch):
    """Patch download/transcribe/plan. Returns a dict tests can tweak."""
    import clipper.download
    import clipper.planner
    import clipper.transcribe

    state = {"video": None, "rounds": [], "exclude_seen": [], "download_into_work": False}

    def fetch(source, workdir):
        if state["download_into_work"]:
            workdir.mkdir(parents=True, exist_ok=True)
            dst = workdir / "source.mp4"
            shutil.copy(state["video"], dst)
            return dst
        return state["video"]

    def plan(segments, settings, **kw):
        state["exclude_seen"].append(kw.get("exclude"))
        return state["rounds"].pop(0) if state["rounds"] else []

    words = [{"start": 0.0, "end": 0.5, "word": "hi"}]
    transcript = {"language": "en", "duration": 12.0,
                  "segments": [{"id": 0, "start": 0.0, "end": 12.0, "text": "hi", "words": words}]}
    monkeypatch.setattr(clipper.download, "fetch_source", fetch)
    monkeypatch.setattr(clipper.transcribe, "transcribe", lambda *a, **k: transcript)
    monkeypatch.setattr(clipper.planner, "plan_clips", plan)
    return state


def make_session(tmp_path, fakes, video):
    fakes["video"] = video
    return ClipSession("x.mp4", PipelineOptions(out_dir=tmp_path / "out"), Settings(api_key="k"))


@needs_ffmpeg
def test_second_round_skips_used_moments_and_continues_numbering(tmp_path, fakes, wide_video):
    fakes["rounds"] = [[clip(0, 4, "first"), clip(4, 8, "second")], [clip(8, 12, "third")]]
    s = make_session(tmp_path, fakes, wide_video)
    s.prepare()
    r1 = s.make_clips()
    r2 = s.make_clips()
    names = sorted(p.name for p in (tmp_path / "out" / "clips").glob("*.mp4"))
    assert names == ["clip_01_first.mp4", "clip_02_second.mp4", "clip_03_third.mp4"]
    assert len(r1) == 2 and len(r2) == 1 and len(s.clips) == 3
    assert fakes["exclude_seen"][0] is None
    assert fakes["exclude_seen"][1] == [(0, 4), (4, 8)]


@needs_ffmpeg
def test_no_more_clips_in_a_later_round_is_reported(tmp_path, fakes, wide_video):
    fakes["rounds"] = [[clip(0, 4)], []]
    s = make_session(tmp_path, fakes, wide_video)
    s.prepare()
    s.make_clips()
    with pytest.raises(NoClipsFound, match="No more"):
        s.make_clips()


@needs_ffmpeg
def test_numbering_continues_after_clips_from_an_earlier_video(tmp_path, fakes, wide_video):
    clips_dir = tmp_path / "out" / "clips"
    clips_dir.mkdir(parents=True)
    (clips_dir / "clip_07_old.mp4").write_bytes(b"x")
    fakes["rounds"] = [[clip(0, 4, "new")]]
    s = make_session(tmp_path, fakes, wide_video)
    s.prepare()
    s.make_clips()
    assert (clips_dir / "clip_08_new.mp4").exists() and (clips_dir / "clip_07_old.mp4").exists()


@needs_ffmpeg
def test_cleanup_keeps_only_the_clips_and_removes_the_downloaded_video(tmp_path, fakes, wide_video):
    fakes["download_into_work"] = True
    fakes["rounds"] = [[clip(0, 4, "a"), clip(4, 8, "b")]]
    s = make_session(tmp_path, fakes, wide_video)
    s.prepare()
    s.make_clips()
    out = tmp_path / "out"
    assert (out / "work" / "source.mp4").exists() and (out / "transcript.json").exists()
    assert (out / "plan.json").exists() and list((out / "clips").glob("*.ass"))

    removed = s.cleanup()

    assert not (out / "work").exists()
    assert not (out / "transcript.json").exists() and not (out / "plan.json").exists()
    left = sorted(p.name for p in out.rglob("*") if p.is_file())
    assert left == ["clip_01_a.mp4", "clip_02_b.mp4"]
    assert len(removed) >= 5
    assert wide_video.exists()  # the test's own original is untouched


@needs_ffmpeg
def test_cleanup_never_deletes_a_video_you_supplied(tmp_path, fakes, wide_video):
    mine = tmp_path / "my videos" / "talk.mp4"
    mine.parent.mkdir()
    shutil.copy(wide_video, mine)
    fakes["rounds"] = [[clip(0, 4, "a")]]
    s = make_session(tmp_path, fakes, mine)
    s.prepare()
    s.make_clips()
    s.cleanup()
    assert mine.exists()
    assert (tmp_path / "out" / "clips" / "clip_01_a.mp4").exists()


@needs_ffmpeg
def test_cleanup_leaves_unrelated_files_alone(tmp_path, fakes, wide_video):
    out = tmp_path / "out"
    (out / "work").mkdir(parents=True)
    (out / "work" / "my-notes.txt").write_text("keep")
    (out / "readme.txt").write_text("keep")
    (out / "clips").mkdir()
    (out / "clips" / "holiday.ass").write_text("not ours")
    fakes["rounds"] = [[clip(0, 4, "a")]]
    s = make_session(tmp_path, fakes, wide_video)
    s.prepare()
    s.make_clips()
    s.cleanup()
    assert (out / "work" / "my-notes.txt").exists()  # work dir kept: it was not empty
    assert (out / "readme.txt").exists() and (out / "clips" / "holiday.ass").exists()
    assert not list((out / "clips").glob("clip_*.ass"))


# --------------------------------------------------------------------------
# The question loop (no video needed)
# --------------------------------------------------------------------------
class FakeSession:
    def __init__(self, rounds):
        self.rounds = list(rounds)  # each item: list of clips, or an Exception to raise
        self.clips = []
        self.cleaned = 0
        self.calls = 0
        self.out = Path("out")
        self.clips_dir = Path("out/clips")

    def make_clips(self):
        self.calls += 1
        item = self.rounds.pop(0)
        if isinstance(item, Exception):
            raise item
        new = [{"path": f"out/clips/clip_{len(self.clips) + i + 1:02d}.mp4", "duration": 30.0, "title": "t"}
               for i in range(item)]
        self.clips += new
        return new

    def cleanup(self):
        self.cleaned += 1
        return [Path("a"), Path("b")]


def answers(*given):
    queue = list(given)
    asked = []

    def ask(question):
        asked.append(question)
        return queue.pop(0)

    ask.asked = asked
    return ask


def test_yes_makes_another_round_then_no_cleans_up():
    s, ask, log = FakeSession([2, 1]), answers(True, False), []
    assert run_session(s, ask, log.append, interactive=True, keep_files=False) == 0
    assert s.calls == 2 and s.cleaned == 1 and len(ask.asked) == 2
    assert "Cleaned up 2 temporary file(s). Kept 3 clip(s)" in log[-1]


def test_no_right_away_cleans_up():
    s = FakeSession([2])
    assert run_session(s, answers(False), [].append, interactive=True, keep_files=False) == 0
    assert s.calls == 1 and s.cleaned == 1


def test_keep_files_never_cleans_up():
    s = FakeSession([2])
    run_session(s, answers(False), [].append, interactive=True, keep_files=True)
    assert s.cleaned == 0


def test_non_interactive_does_not_ask_or_clean():
    s, ask, log = FakeSession([2]), answers(), []
    assert run_session(s, ask, log.append, interactive=False, keep_files=False) == 0
    assert s.cleaned == 0 and ask.asked == [] and "Kept the working files" in log[-1]


def test_first_round_failure_keeps_everything():
    s = FakeSession([NoClipsFound("none")])
    assert run_session(s, answers(), [].append, interactive=True, keep_files=False) == 1
    assert s.cleaned == 0
    s = FakeSession([PlannerError("429")])
    assert run_session(s, answers(), [].append, interactive=True, keep_files=False) == 2
    assert s.cleaned == 0


def test_running_out_of_clips_ends_the_loop_and_cleans_up():
    s, log = FakeSession([2, NoClipsFound("No more suitable clips found in this video.")]), []
    assert run_session(s, answers(True), log.append, interactive=True, keep_files=False) == 0
    assert s.calls == 2 and s.cleaned == 1 and any("No more suitable" in l for l in log)


def test_planner_error_later_offers_a_retry():
    s = FakeSession([2, PlannerError("rate limited"), 1])
    ask = answers(True, True, False)  # more? yes / try again? yes / more? no
    assert run_session(s, ask, [].append, interactive=True, keep_files=False) == 0
    assert s.calls == 3 and s.cleaned == 1 and "Try again?" in ask.asked[1]


def test_planner_error_later_then_decline_cleans_up():
    s = FakeSession([2, PlannerError("rate limited")])
    assert run_session(s, answers(True, False), [].append, interactive=True, keep_files=False) == 0
    assert s.cleaned == 1


def test_ask_yes_no_parsing(monkeypatch):
    from clipper.cli import ask_yes_no

    typed = iter(["maybe", "YES"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    assert ask_yes_no("q") is True

    monkeypatch.setattr("builtins.input", lambda prompt="": "")
    assert ask_yes_no("q") is False and ask_yes_no("q", default=True) is True

    def eof(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert ask_yes_no("q") is False


@needs_ffmpeg
def test_main_end_to_end_yes_then_no(tmp_path, fakes, wide_video, monkeypatch, capsys):
    """python -m clipper ... answering y then n: two rounds, then only the clips remain."""
    from clipper.cli import main

    fakes["video"] = wide_video
    fakes["download_into_work"] = True
    fakes["rounds"] = [[clip(0, 4, "one")], [clip(4, 8, "two")]]
    typed = iter(["y", "n"])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    code = main(["x.mp4", "-o", str(tmp_path / "out"), "--no-watermark"])

    assert code == 0
    files = sorted(p.name for p in (tmp_path / "out").rglob("*") if p.is_file())
    assert files == ["clip_01_one.mp4", "clip_02_two.mp4"]
    assert "Cleaned up" in capsys.readouterr().err
