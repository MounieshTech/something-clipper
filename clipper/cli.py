"""Command line entry point: python -m clipper <video file or URL>."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from clipper.config import get_settings


def _log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "clip"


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
    p.add_argument("--no-captions", action="store_true")
    p.add_argument("--reuse-transcript", action="store_true", help="Skip transcription if transcript.json exists")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    if args.whisper:
        settings.whisper_model = args.whisper

    from clipper.download import fetch_source
    from clipper.planner import PlannerError, plan_clips
    from clipper.render import render_clip
    from clipper.transcribe import load_transcript, save_transcript, transcribe

    out = Path(args.out)
    work = out / "work"
    clips_dir = out / "clips"
    out.mkdir(parents=True, exist_ok=True)

    _log("1/4 Getting video...")
    video = fetch_source(args.source, work)

    transcript_path = out / "transcript.json"
    if args.reuse_transcript and transcript_path.is_file():
        _log("2/4 Reusing saved transcript")
        transcript = load_transcript(transcript_path)
    else:
        _log(f"2/4 Transcribing locally (whisper '{settings.whisper_model}')...")
        transcript = transcribe(video, work, settings.whisper_model, args.language)
        save_transcript(transcript, transcript_path)

    _log("3/4 Choosing clips with OpenRouter...")
    try:
        clips = plan_clips(
            transcript["segments"], settings,
            min_len=args.min_len, max_len=args.max_len, max_clips=args.max_clips,
        )
    except PlannerError as exc:
        _log(f"Planning failed: {exc}")
        return 2
    (out / "plan.json").write_text(
        json.dumps([c.to_dict() for c in clips], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not clips:
        _log("No suitable clips found. Try a longer video or a wider --min-len/--max-len.")
        return 1

    _log(f"4/4 Rendering {len(clips)} clip(s)...")
    all_words = [w for seg in transcript["segments"] for w in seg["words"]]
    for i, clip in enumerate(clips, 1):
        path = clips_dir / f"clip_{i:02d}_{_slug(clip.title)}.mp4"
        render_clip(video, clip, all_words, path, aspect=args.aspect, captions=not args.no_captions)
        _log(f"  [{i}/{len(clips)}] {path}  ({clip.duration:.0f}s) {clip.title}")

    _log(f"Done. Clips are in {clips_dir}")
    return 0
