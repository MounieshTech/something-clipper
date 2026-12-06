from clipper.subtitles import boxes_from_ocr, cover_filters, find_text_regions


def caption(y0=0.82, y1=0.88):
    return (0.2, y0, 0.8, y1, 0.9)


def test_stable_bottom_band_is_found():
    frames = [[caption()] for _ in range(10)]
    r = find_text_regions(frames)
    assert len(r) == 1 and r[0].y0 < 0.82 and r[0].y1 > 0.88 and r[0].share == 1.0


def test_rare_text_ignored():
    frames = [[caption()]] + [[] for _ in range(9)]
    assert find_text_regions(frames) == []


def test_middle_text_ignored():
    frames = [[(0.2, 0.4, 0.8, 0.46, 0.9)] for _ in range(10)]
    assert find_text_regions(frames) == []


def test_low_confidence_ignored():
    frames = [[(0.2, 0.82, 0.8, 0.88, 0.3)] for _ in range(10)]
    assert find_text_regions(frames) == []


def test_ocr_parse_and_cover():
    res = [[[[10, 80], [90, 80], [90, 90], [10, 90]], "HI", "0.9"], "junk"]
    assert boxes_from_ocr(res, 100, 100) == [(0.1, 0.8, 0.9, 0.9, 0.9)]
    r = find_text_regions([[caption()]] * 5)
    f = cover_filters(r, 1920, 1080)
    assert f.startswith("drawbox=") and f.endswith(",")
