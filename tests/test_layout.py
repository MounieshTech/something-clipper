from clipper.analysis import Analysis, Face, Sample
from clipper.layout import is_video_call, plan_call_layout, plan_layout, speaker_per_sample

W, H = 1920, 1080


def call_sample(t, left_mouth=0.0, right_mouth=0.0, seam=8.0):
    return Sample(
        t=t,
        seam=seam,
        faces=[
            Face(cx=480, cy=500, w=200, h=240, score=0.95, mouth=left_mouth),
            Face(cx=1440, cy=520, w=210, h=250, score=0.95, mouth=right_mouth),
        ],
    )


def analysis(samples, duration):
    return Analysis(src_w=W, src_h=H, duration=duration, samples=samples)


def test_detects_a_video_call():
    a = analysis([call_sample(i * 0.125) for i in range(40)], 5.0)
    assert is_video_call(a)


def test_same_camera_two_shot_without_a_divider_is_not_a_call():
    a = analysis([call_sample(i * 0.125, seam=0.0) for i in range(40)], 5.0)
    assert not is_video_call(a)


def test_one_face_is_not_a_call():
    s = [Sample(t=i * 0.125, seam=8.0, faces=[Face(cx=900, cy=500, w=200, h=240, score=0.9)]) for i in range(40)]
    assert not is_video_call(analysis(s, 5.0))


def test_face_reaching_deep_into_the_other_window_is_not_a_call():
    def sm(t):
        return Sample(t=t, seam=8.0, faces=[Face(cx=900, cy=500, w=600, h=600, score=0.9),
                                            Face(cx=1500, cy=500, w=300, h=300, score=0.9)])
    assert not is_video_call(analysis([sm(i * 0.125) for i in range(40)], 5.0))


def test_speaker_follows_the_moving_mouth():
    samples = [call_sample(i * 0.125, left_mouth=6.0, right_mouth=0.1) for i in range(16)]
    samples += [call_sample(2.0 + i * 0.125, left_mouth=0.1, right_mouth=6.0) for i in range(16)]
    spk = speaker_per_sample(analysis(samples, 4.0))
    assert spk[3] == "L" and spk[-3] == "R"


def test_speaker_keeps_previous_when_both_are_quiet():
    samples = [call_sample(i * 0.125, left_mouth=6.0, right_mouth=0.1) for i in range(10)]
    samples += [call_sample(1.25 + i * 0.125, 0.0, 0.0) for i in range(10)]
    spk = speaker_per_sample(analysis(samples, 2.5))
    assert spk[-1] == "L"


def times(n, step=0.125):
    return [i * step for i in range(n)]


def test_one_long_speaker_shows_only_that_person():
    segs = plan_call_layout(times(80), ["L"] * 80, 10.0)
    assert [(s.kind, s.panel) for s in segs] == [("track", "L")]
    assert segs[0].start == 0 and segs[0].end == 10.0


def test_back_and_forth_is_stacked():
    spk = (["L"] * 12 + ["R"] * 12) * 3
    segs = plan_call_layout(times(len(spk)), spk, len(spk) * 0.125)
    assert [s.kind for s in segs] == ["stack"]


def test_split_only_in_part_of_the_clip():
    # L talks 0-12s alone, then a quick exchange, then R talks alone to the end
    spk = ["L"] * 96 + (["R"] * 8 + ["L"] * 8) * 3 + ["R"] * 120
    t = times(len(spk))
    segs = plan_call_layout(t, spk, len(spk) * 0.125, window=2.0)
    kinds = [s.kind for s in segs]
    assert "stack" in kinds and "track" in kinds
    assert segs[0].kind == "track" and segs[0].panel == "L"
    assert segs[-1].kind == "track" and segs[-1].panel == "R"


def test_segments_are_contiguous_and_cover_the_clip():
    spk = ["L"] * 40 + ["R"] * 5 + ["L"] * 40 + ["R"] * 60
    segs = plan_call_layout(times(len(spk)), spk, len(spk) * 0.125)
    assert segs[0].start == 0 and abs(segs[-1].end - len(spk) * 0.125) < 1e-9
    for a, b in zip(segs, segs[1:]):
        assert a.end == b.start
        assert (a.kind, a.panel) != (b.kind, b.panel)


def test_no_segment_is_shorter_than_the_minimum():
    spk = ["L"] * 30 + ["R"] * 3 + ["L"] * 30 + ["R"] * 4 + ["L"] * 60
    segs = plan_call_layout(times(len(spk)), spk, len(spk) * 0.125, window=0.5, min_segment=3.0)
    assert all(s.duration >= 3.0 - 1e-9 for s in segs) or len(segs) == 1


def test_plan_layout_respects_allow_split():
    a = analysis([call_sample(i * 0.125, left_mouth=6.0, right_mouth=6.0 if i % 16 > 8 else 0.1) for i in range(80)], 10.0)
    on, rep_on = plan_layout(a, allow_split=True)
    off, rep_off = plan_layout(a, allow_split=False)
    assert rep_on["video_call"] is True and rep_off["video_call"] is False
    assert [s.kind for s in off] == ["track"]


def cam_sample(t, x=1700, y=250, w=200, h=230):
    return Sample(t=t, faces=[Face(cx=x, cy=y, w=w, h=h, score=0.9)])


def test_facecam_in_a_corner_is_found():
    from clipper.layout import detect_facecam
    a = analysis([cam_sample(i * 0.125) for i in range(40)], 5.0)
    assert detect_facecam(a) is not None
    segs, report = plan_layout(a)
    assert segs[0].kind == "cam" and report["facecam"]


def test_facecam_not_used_when_splitting_is_off_or_face_is_big_or_moves():
    from clipper.layout import detect_facecam
    assert plan_layout(analysis([cam_sample(i * 0.125) for i in range(40)], 5.0), allow_split=False)[0][0].kind == "track"
    assert detect_facecam(analysis([cam_sample(i * 0.125, w=700, h=800) for i in range(40)], 5.0)) is None
    moving = [cam_sample(i * 0.125, x=1500 + (i % 8) * 60, y=200 + (i % 5) * 90) for i in range(40)]
    assert detect_facecam(analysis(moving, 5.0)) is None


def test_centre_face_is_not_a_facecam():
    from clipper.layout import detect_facecam
    assert detect_facecam(analysis([cam_sample(i * 0.125, x=960, y=540) for i in range(40)], 5.0)) is None


def test_validate_layout_valid():
    from clipper.layout import Segment, validate_layout
    seg = Segment(0.0, 2.0, "track", None)
    seg.path = [(0.0, 100.0), (1.0, 200.0), (2.0, 300.0)]
    assert validate_layout([seg], src_w=1920, crop_w=608) == []


def test_validate_layout_out_of_bounds_x():
    from clipper.layout import Segment, validate_layout
    seg = Segment(0.0, 1.0, "track", None)
    seg.path = [(0.0, -5.0), (1.0, 1400.0)]
    warnings = validate_layout([seg], src_w=1920, crop_w=608)
    assert len(warnings) >= 2
    assert any("out-of-bounds" in w for w in warnings)


def test_validate_layout_whip_pan_and_flicker():
    from clipper.layout import Segment, validate_layout
    flicker = Segment(0.0, 0.1, "track", None)
    whip = Segment(0.1, 1.1, "track", None)
    whip.path = [(0.1, 0.0), (0.2, 500.0)]  # 5000 px/s >> 1.25 * 608
    warnings = validate_layout([flicker, whip], src_w=1920, crop_w=608)
    assert any("flicker guard" in w for w in warnings)
    assert any("whip-pan" in w for w in warnings)
