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
    p.add_argument("--max-clips", type=int, default=None,
                   help="Most clips per round (default: automatic, about one per 4 minutes of video)")
    p.add_argument("--min-score", type=float, default=6.0,
                   help="Quality bar 0-10 a clip must reach after review (default 6; higher = fewer, better clips)")
    p.add_argument("--no-review", action="store_true", help="Skip the AI review of chosen clips (faster)")
    p.add_argument("--no-analysis", action="store_true",
                   help="Skip the whole-video analysis; search the video in plain time windows instead")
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

    fin = p.add_argument_group("after the clips are made")
    fin.add_argument("--no-ask", action="store_true",
                     help="Do not ask about more clips and do not delete anything (old behaviour)")
    fin.add_argument("--keep-files", action="store_true",
                     help="Ask about more clips, but never delete the source video, transcript or plan")

    lay = p.add_argument_group("layout")
    lay.add_argument("--focus", choices=["speaker", "pair"], default="speaker",
                     help="speaker: centre whoever is talking (largest face when nobody is); "
                          "pair: centre two nearby faces together")
    lay.add_argument("--subtitles", choices=["auto", "keep", "off"], default="keep",
                     help="auto: detect subtitles burned into the source and hide them (experimental); "
                          "keep/off: leave the picture as it is (default)")
    lay.add_argument("--no-split", action="store_true",
                     help="Never use the stacked two-person layout for video calls")
    return p


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "models":
        from clipper.models_cmd import models_main

        return models_main(raw[1:])
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.whisper:
        settings.whisper_model = args.whisper

    from clipper.pipeline import ClipSession, PipelineOptions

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
        min_score=args.min_score,
        review=not args.no_review,
        language=args.language,
        reuse_transcript=args.reuse_transcript,
        captions=not (args.no_captions or args.source_has_captions),
        caption_position=args.caption_position,
        watermark_text=wm_text,
        watermark_position=args.watermark_pos,
        watermark_opacity=args.watermark_opacity,
        split_layout=not args.no_split,
        focus=args.focus,
        subtitles=args.subtitles,
        analysis=not args.no_analysis,
    )

    steps = {"download": "1/4", "transcribe": "2/4", "analyze": "2/4", "plan": "3/4", "render": "4/4", "done": "Done"}
    session = ClipSession(args.source, options, settings, lambda stage, msg: _log(f"{steps.get(stage, '')} {msg}"))
    session.prepare()

    interactive = not args.no_ask and sys.stdin.isatty()
    if not args.no_ask and not interactive:
        _log("Not running in an interactive terminal: skipping the questions and keeping all files.")
    return run_session(session, ask_yes_no, _log, interactive=interactive, keep_files=args.keep_files)


def ask_yes_no(question: str, default: bool = False) -> bool:
    """y/yes or n/no; Enter takes the default; a closed input counts as no."""
    hint = "[Y/n]" if default else "[y/N]"
    while True:
        try:
            answer = input(f"{question} {hint}: ").strip().lower()
        except EOFError:
            return False
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please type y or n.")


def run_session(session, ask, log, interactive: bool, keep_files: bool) -> int:
    """Make clips, ask whether to make more, and clean up when the answer is no.

    Returns the process exit code. Nothing is deleted if the first round fails (so the
    transcript can be reused) or if the run is not interactive."""
    from clipper.pipeline import NoClipsFound
    from clipper.planner import PlannerError

    first_round = True
    while True:
        try:
            new = session.make_clips()
        except PlannerError as exc:
            log(f"Planning failed: {exc}")
            if first_round:
                return 2
            if interactive and ask("Try again?"):
                continue
            break
        except NoClipsFound as exc:
            log(str(exc))
            if first_round:
                return 1
            break
        first_round = False

        for c in new:
            log(f"  {Path(c['path']).name}  ({c['duration']:.0f}s) {c['title']}")
        if not interactive:
            break
        if not ask("Do you want to create more clips from this video?\n"
                   "  (no = delete the downloaded video and temporary files, keep only the clips)"):
            break

    if interactive and not keep_files:
        removed = session.cleanup()
        log(f"Cleaned up {len(removed)} temporary file(s). Kept {len(session.clips)} clip(s) in {session.clips_dir}")
    elif not interactive:
        log(f"Kept the working files in {session.out} (use --reuse-transcript to skip transcribing next time).")
    return 0
