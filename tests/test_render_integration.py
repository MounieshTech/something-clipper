"""Render real (synthetic) video through FFmpeg. Skipped when ffmpeg/opencv are missing."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

cv2 = pytest.importorskip("cv2")
pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")

from clipper.analysis import Analysis, Face, Sample  # noqa: E402
from clipper.config import Settings  # noqa: E402
from clipper.layout import Segment  # noqa: E402
from clipper.pipeline import PipelineOptions, run_pipeline  # noqa: E402
from clipper.planner import Clip  # noqa: E402
from clipper.render import RenderOptions, build_graph, portrait_crop_size, probe_dimensions, render_clip  # noqa: E402
from clipper.watermark import Watermark  # noqa: E402


@pytest.fixture(scope="module")
def wide_video(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("media") / "wide.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25:duration=8",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=8", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(path)],
        check=True,
    )
    return path


def fake_analysis(duration=8.0, w=1280, h=720):
    return Analysis(
        src_w=w, src_h=h, duration=duration,
        samples=[Sample(t=i * 0.125, faces=[Face(cx=900, cy=300, w=120, h=140, score=0.95)]) for i in range(int(duration * 8))],
    )


def clip(start=0.0, end=6.0):
    return Clip(start=start, end=end, start_segment=0, end_segment=1, title="t", reason="", score=5)


def duration_of(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def test_portrait_crop_size():
    assert portrait_crop_size(1920, 1080) == (606, 1080)
    assert portrait_crop_size(1080, 1920) is None


def test_graph_for_a_single_segment_has_no_concat():
    graph, report = build_graph([Segment(0, 6, "track")], fake_analysis(), "c.ass")
    assert "concat" not in graph and "trim" not in graph
    assert graph.endswith("[vc]ass=c.ass[v]") or ";[vc]ass=c.ass[v]" in graph
    assert report[0]["kind"] == "track"


def test_graph_for_several_segments_trims_and_concats():
    segs = [Segment(0, 2, "track", "L"), Segment(2, 4, "stack"), Segment(4, 6, "track", "R")]
    graph, report = build_graph(segs, fake_analysis(), None)
    assert graph.count("trim=") == 3 and "concat=n=3:v=1:a=0[vc]" in graph and "vstack" in graph
    assert [r["kind"] for r in report] == ["track", "stack", "track"]


def test_render_9x16_with_watermark_and_captions(wide_video, tmp_path):
    words = [{"start": i * 0.5, "end": i * 0.5 + 0.4, "word": f"w{i}"} for i in range(10)]
    out = render_clip(wide_video, clip(), words, tmp_path / "c.mp4", RenderOptions(watermark=Watermark()), fake_analysis())
    assert probe_dimensions(out) == (1080, 1920)
    assert abs(duration_of(out) - 6.0) < 0.2
    ass = (tmp_path / "c.ass").read_text()
    assert "clipsome" in ass
    report = json.loads((tmp_path / "c.layout.json").read_text())
    assert report["video_call"] is False and report["render"][0]["keyframes"]


def test_render_multi_segment_keeps_audio_and_video_length_equal(wide_video, tmp_path, monkeypatch):
    import clipper.render as render

    segs = [Segment(0, 2, "track", "L"), Segment(2, 4, "stack"), Segment(4, 6, "track", "R")]
    monkeypatch.setattr(render, "plan_layout", lambda a, allow_split=True: (segs, {"video_call": True}))
    out = render_clip(wide_video, clip(), [], tmp_path / "m.mp4", RenderOptions(captions=False), fake_analysis())
    assert probe_dimensions(out) == (1080, 1920)
    streams = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    durations = {s.split(",")[0]: float(s.split(",")[1]) for s in streams}
    assert abs(durations["video"] - durations["audio"]) < 0.15


def test_no_watermark_and_no_captions_means_no_ass_file(wide_video, tmp_path):
    render_clip(wide_video, clip(), [], tmp_path / "n.mp4", RenderOptions(watermark=None, captions=False), fake_analysis())
    assert not (tmp_path / "n.ass").exists()


def test_landscape_output_is_left_uncropped(wide_video, tmp_path):
    out = render_clip(wide_video, clip(), [], tmp_path / "l.mp4", RenderOptions(aspect="16:9", watermark=Watermark()))
    assert probe_dimensions(out) == (1280, 720)


def test_pipeline_end_to_end_with_fakes(wide_video, tmp_path, monkeypatch):
    import clipper.download
    import clipper.planner
    import clipper.transcribe

    segments = [{"id": i, "start": i * 2.0, "end": i * 2.0 + 2.0, "text": f"line {i}",
                 "words": [{"start": i * 2.0, "end": i * 2.0 + 1.0, "word": f"line{i}"}]} for i in range(4)]
    monkeypatch.setattr(clipper.download, "fetch_source", lambda source, workdir: wide_video)
    monkeypatch.setattr(clipper.transcribe, "transcribe", lambda *a, **k: {"language": "en", "duration": 8.0, "segments": segments})
    monkeypatch.setattr(clipper.planner, "plan_clips", lambda *a, **k: [clip(0, 6)])

    stages = []
    opts = PipelineOptions(out_dir=tmp_path / "out", watermark_text="mybrand", subtitles="off", analysis=False)
    result = run_pipeline("x.mp4", opts, Settings(api_key="k"), lambda stage, msg: stages.append(stage))

    assert stages == ["download", "transcribe", "plan", "render", "done"]
    assert len(result.clips) == 1 and Path(result.clips[0]["path"]).is_file()
    assert "mybrand" in Path(result.clips[0]["path"]).with_suffix(".ass").read_text()


def test_pipeline_default_watermark_comes_from_settings(wide_video, tmp_path, monkeypatch):
    import clipper.download
    import clipper.planner
    import clipper.transcribe

    monkeypatch.setattr(clipper.download, "fetch_source", lambda source, workdir: wide_video)
    monkeypatch.setattr(clipper.transcribe, "transcribe", lambda *a, **k: {"language": "en", "duration": 8.0, "segments": []})
    monkeypatch.setattr(clipper.planner, "plan_clips", lambda *a, **k: [clip(0, 4)])
    result = run_pipeline("x.mp4", PipelineOptions(out_dir=tmp_path / "o"), Settings(api_key="k"))
    assert "clipsome" in Path(result.clips[0]["path"]).with_suffix(".ass").read_text()

    result = run_pipeline("x.mp4", PipelineOptions(out_dir=tmp_path / "o2", watermark_text=""), Settings(api_key="k"))
    assert not Path(result.clips[0]["path"]).with_suffix(".ass").exists()


def test_long_crop_expression_is_accepted_by_this_ffmpeg(wide_video, tmp_path):
    """Regression: newer FFmpeg refused crop expressions with ~100+ chained terms."""
    faces_left, faces_right = 300, 1000
    samples = [Sample(t=i * 0.125, faces=[Face(cx=faces_left if i % 6 < 3 else faces_right, cy=300, w=120, h=140, score=0.95)])
               for i in range(64)]
    analysis = Analysis(src_w=1280, src_h=720, duration=8.0, samples=samples)
    out = render_clip(wide_video, clip(0, 8), [], tmp_path / "long.mp4", RenderOptions(captions=False), analysis)
    assert probe_dimensions(out) == (1080, 1920)


def test_ffmpeg_failure_message_surfaces_the_cause(tmp_path):
    from clipper.render import ffmpeg_failure_message

    stderr = "banner\n[Parsed_crop_0] Failed to configure input pad\n[vf#0:0] Error reinitializing filters!\nframe=0\nConversion failed!"
    msg = ffmpeg_failure_message(stderr, tmp_path / "x.ffmpeg.log")
    assert "Failed to configure input pad" in msg and "Error reinitializing filters" in msg and "x.ffmpeg.log" in msg


def test_render_facecam_layout_stacks_screen_and_webcam(wide_video, tmp_path):
    a = fake_analysis()
    a.samples = [Sample(t=i * 0.125, faces=[Face(cx=1100, cy=120, w=110, h=130, score=0.9)]) for i in range(64)]
    out = render_clip(wide_video, clip(), [], tmp_path / "cam.mp4", RenderOptions(captions=False, watermark=None), a)
    assert probe_dimensions(out) == (1080, 1920)
    import json
    rep = json.loads((tmp_path / "cam.layout.json").read_text())
    assert rep["facecam"] and rep["render"][0]["kind"] == "cam"
    x, y, w, h = rep["render"][0]["screen"]
    cx, cy, cw, ch = rep["render"][0]["webcam"]
    assert x + w <= 1280 and y + h <= 720 and cx + cw <= 1280 and cy + ch <= 720
