import pytest

from clipper.captions import ass_time, build_ass, group_words
from clipper.watermark import DEFAULT_WATERMARK, Watermark, make_watermark


def words(n=10, step=0.4):
    return [{"start": i * step, "end": i * step + 0.35, "word": f"w{i}"} for i in range(n)]


def test_ass_time_format():
    assert ass_time(0) == "0:00:00.00"
    assert ass_time(3661.5) == "1:01:01.50"
    assert ass_time(-5) == "0:00:00.00"


def test_group_words_limits_line_size():
    lines = group_words(words(10), max_words=4)
    assert all(len(line) <= 4 for line in lines)
    assert sum(len(line) for line in lines) == 10


def test_group_words_breaks_on_silence():
    ws = [{"start": 0, "end": 0.3, "word": "a"}, {"start": 5, "end": 5.3, "word": "b"}]
    assert len(group_words(ws)) == 2


def test_build_ass_is_relative_to_clip_start_and_escapes_braces():
    ws = [
        {"start": 10.0, "end": 10.5, "word": "hello"},
        {"start": 10.5, "end": 11.0, "word": "{bad}"},
        {"start": 50.0, "end": 50.5, "word": "outside"},
    ]
    ass = build_ass(ws, clip_start=10.0, clip_end=12.0, width=1080, height=1920)
    assert "Dialogue: 0,0:00:00.00" in ass
    assert "OUTSIDE" not in ass
    assert "{bad}" not in ass.upper() and "(BAD)" in ass
    assert "PlayResX: 1080" in ass
    assert "Watermark" not in ass


@pytest.mark.parametrize("pos,align", [("top", "8"), ("middle", "5"), ("bottom", "2")])
def test_caption_position_sets_alignment(pos, align):
    ass = build_ass(words(3), 0, 5, 1080, 1920, caption_position=pos)
    style = next(l for l in ass.splitlines() if l.startswith("Style: Default"))
    assert style.split(",")[18] == align


def test_caption_position_rejects_unknown():
    with pytest.raises(ValueError):
        build_ass(words(3), 0, 5, 1080, 1920, caption_position="left")


def test_default_watermark_is_clipsome():
    assert DEFAULT_WATERMARK == "clipsome"
    assert Watermark().text == "clipsome"


def test_watermark_is_drawn_for_whole_clip_even_without_captions():
    ass = build_ass([], 0, 30, 1080, 1920, watermark=Watermark(text="mybrand"))
    wm_lines = [l for l in ass.splitlines() if l.startswith("Dialogue") and "Watermark" in l]
    assert len(wm_lines) == 1 and wm_lines[0].endswith(",mybrand")
    assert "0:00:00.00,0:00:31.00" in wm_lines[0]


def test_watermark_position_and_opacity():
    wm = Watermark(text="x", position="bottom-left", opacity=1.0)
    assert wm.alignment == 1 and wm.alpha_hex == "00"
    assert Watermark(opacity=0.0).alpha_hex == "FF"
    assert Watermark(opacity=5).opacity == 1.0  # clamped
    with pytest.raises(ValueError):
        Watermark(position="middle")


def test_watermark_text_cannot_inject_ass_override_tags():
    ass = build_ass([], 0, 5, 1080, 1920, watermark=Watermark(text="{\\an5}hi"))
    line = next(l for l in ass.splitlines() if "Watermark," in l and l.startswith("Dialogue"))
    text = line.split("0,0,0,,", 1)[1]
    assert text == "(an5)hi"  # braces and backslash neutralised


def test_make_watermark_empty_means_none():
    assert make_watermark("") is None
    assert make_watermark("   ") is None
    assert make_watermark(None) is None
    assert make_watermark(" brand ").text == "brand"
