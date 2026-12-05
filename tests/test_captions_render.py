from clipper.captions import ass_time, build_ass, group_words
from clipper.render import build_filter, crop_x_expression, plan_crop_positions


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


def test_crop_not_needed_for_portrait_source():
    assert plan_crop_positions([], 10, src_w=720, src_h=1280) is None


def test_crop_centers_when_no_faces():
    crop_w, crop_h, pos = plan_crop_positions([], 10, 1920, 1080)
    assert (crop_w, crop_h) == (606, 1080)
    assert pos == [(0.0, (1920 - 606) // 2)]


def test_crop_follows_face_but_ignores_small_jitter():
    # Face parked at 25% of the frame, with tiny wobble: one stable position.
    centers = [(t / 2, 0.25 + (0.002 if t % 2 else 0)) for t in range(16)]
    _, _, pos = plan_crop_positions(centers, 8, 1920, 1080)
    assert all(x < 1920 / 2 - 606 / 2 for _, x in pos)
    assert len({x for _, x in pos}) <= 2


def test_crop_moves_when_speaker_changes():
    centers = [(t / 2, 0.2) for t in range(8)] + [(4 + t / 2, 0.8) for t in range(8)]
    _, _, pos = plan_crop_positions(centers, 8, 1920, 1080)
    assert len(pos) == 2 and pos[0][1] < pos[1][1]


def test_crop_expression_and_filter():
    assert crop_x_expression([(0.0, 100)]) == "100"
    assert crop_x_expression([(0.0, 100), (4.0, 300)]) == "if(lt(t,4.0),100,300)"
    vf = build_filter((606, 1080, [(0.0, 100)]), "c.ass")
    assert vf.startswith("crop=w=606:h=1080:x='100':y=0,scale=1080:1920")
    assert vf.endswith("ass=c.ass")
    assert build_filter(None, None) == "null"
