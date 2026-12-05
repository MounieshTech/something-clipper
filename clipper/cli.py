"""Command line entry point: python -m clipper <video file or URL>."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from clipper.captions import CAPTION_POSITIONS
from clipper.config import get_settings
from clipper.watermark import POSITIONS as WATERMARK_POSITIONS


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="clipper", description="Turn a long video into captioned short clips.")
    p.add_argument("source", help="Local video file or http(s) URL (YouTube etc.)")
    p.add_argument("-o", "--out", default="out", help="Output folder (default: ./out)")
    p.add_argument("--aspect", choices=["9:16", "16:9"], default="9:16")
    p.add_argument("--min-len", type=float, default=20.0, help="Minimum clip seconds")
    p.add_argument("--max-len", type=float, default=60.0, help="Maximum clip seconds")
    p.add_argument("--max-clips", type=int, default=5)
    p.add_argument("--whisper", default=None, help="Whisper size: tiny/base/small/medium")
    p.add_argument("--language", default=None, help="Force transcript language, e.g. en")
    p.add_argument("--reuse-transcript", action="store_true", help="Skip transcription if transcript.json exists")

    cap = p.add_argument_group("captions")
    cap.add_argument("--no-captions", action="store_true", help="Do not draw our captions")
    cap.add_argument("--source-has-captions", action="store_true",
                     help="The video already has burned-in captions: do not add ours on top")
    cap.add_argument("--caption-position", choices=CAPTION_POSITIONS, default="bottom")

    wm = p.add_argument_group("watermark")
    wm.add_argument("--watermark", default=None, metavar="TEXT",
                    help="Watermark text (default: WATERMARK_TEXT from .env, else 'clipsome')")
    wm.add_argument("--no-watermark", action="store_true", help="No watermark")
    wm.add_argument("--watermark-pos", choices=list(WATERMARK_POSITIONS), default="top-right")
    wm.add_argument("--watermark-opacity", type=float, default=0.7, help="0 (invisible) to 1 (solid)")

    lay = p.add_argument_group("layout")
    lay.add_argument("--no-split", action="store_true",
                     help="Never use the stacked two-person layout for video calls")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.whisper:
        settings.whisper_model = args.whisper

    from clipper.pipeline import NoClipsFound, PipelineOptions, run_pipeline
    from clipper.planner import PlannerError

    if args.no_watermark:
        wm_text: str | None = ""
    else:
        wm_text = args.watermark  # None -> settings default

    options = PipelineOptions(
        out_dir=Path(args.out),
        aspect=args.aspect,
        min_len=args.min_len,
        max_len=args.max_len,
        max_clips=args.max_clips,
        language=args.language,
        reuse_transcript=args.reuse_transcript,
        captions=not (args.no_captions or args.source_has_captions),
        caption_position=args.caption_position,
        watermark_text=wm_text,
        watermark_position=args.watermark_pos,
        watermark_opacity=args.watermark_opacity,
        split_layout=not args.no_split,
    )

    steps = {"download": "1/4", "transcribe": "2/4", "plan": "3/4", "render": "4/4", "done": "Done"}
    try:
        result = run_pipeline(args.source, options, settings, lambda stage, msg: _log(f"{steps.get(stage, '')} {msg}"))
    except PlannerError as exc:
        _log(f"Planning failed: {exc}")
        return 2
    except NoClipsFound as exc:
        _log(str(exc))
        return 1

    for i, c in enumerate(result.clips, 1):
        _log(f"  [{i}] {c['path']}  ({c['duration']:.0f}s) {c['title']}")
    return 0
