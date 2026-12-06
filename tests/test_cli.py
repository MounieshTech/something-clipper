from clipper.cli import build_parser


def parse(*args):
    return build_parser().parse_args(["video.mp4", *args])


def test_defaults():
    a = parse()
    assert a.watermark is None and not a.no_watermark and a.watermark_pos == "top-right"
    assert a.caption_position == "bottom" and not a.no_captions and not a.source_has_captions and not a.no_split


def test_watermark_options():
    a = parse("--watermark", "mybrand", "--watermark-pos", "bottom-left", "--watermark-opacity", "0.5")
    assert (a.watermark, a.watermark_pos, a.watermark_opacity) == ("mybrand", "bottom-left", 0.5)
    assert parse("--no-watermark").no_watermark


def test_caption_and_layout_options():
    a = parse("--source-has-captions", "--caption-position", "top", "--no-split")
    assert a.source_has_captions and a.caption_position == "top" and a.no_split


def test_settings_models_for():
    from clipper.config import Settings
    s = Settings(models=["m1", "m2"], review_models=[], analysis_models=[])
    assert s.models_for("pick") == ["m1", "m2"]
    assert s.models_for("other") == ["m1", "m2"]
    assert s.models_for("analysis") == ["m1", "m2"]
    assert s.models_for("review") == ["m2", "m1"]

    s2 = Settings(models=["m1", "m2"], review_models=["r1"], analysis_models=["a1"])
    assert s2.models_for("analysis") == ["a1"]
    assert s2.models_for("review") == ["r1"]
    assert s2.models_for("pick") == ["m1", "m2"]
