"""The whole job as one function, so a command line, a web backend or a test can call it.

    result = run_pipeline("talk.mp4", PipelineOptions(out_dir=Path("out")), settings, progress=print)

`progress(stage, message)` is called as work proceeds (stage is one of: download,
transcribe, plan, render, done) so a frontend can show it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from clipper.config import Settings
from clipper.render import RenderOptions
from clipper.watermark import make_watermark

Progress = Callable[[str, str], None]


class NoClipsFound(RuntimeError):
    pass


@dataclass
class PipelineOptions:
    out_dir: Path = Path("out")
    aspect: str = "9:16"
    min_len: float = 20.0
    max_len: float = 60.0
    max_clips: int = 5
    language: str | None = None
    reuse_transcript: bool = False
    captions: bool = True
    caption_position: str = "bottom"
    watermark_text: str | None = None  # None -> use the setting; "" -> no watermark
    watermark_position: str = "top-right"
    watermark_opacity: float = 0.7
    split_layout: bool = True


@dataclass
class PipelineResult:
    out_dir: Path
    clips: list[dict] = field(default_factory=list)  # {"path","title","start","end","score","reason"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "clip"


def run_pipeline(
    source: str,
    options: PipelineOptions,
    settings: Settings,
    progress: Progress | None = None,
) -> PipelineResult:
    # heavy imports stay inside so importing this module is cheap
    from clipper.download import fetch_source
    from clipper.planner import plan_clips
    from clipper.render import render_clip
    from clipper.transcribe import load_transcript, save_transcript, transcribe

    say: Progress = progress or (lambda stage, message: None)
    out = options.out_dir
    work = out / "work"
    clips_dir = out / "clips"
    out.mkdir(parents=True, exist_ok=True)

    say("download", "Getting video")
    video = fetch_source(source, work)

    transcript_path = out / "transcript.json"
    if options.reuse_transcript and transcript_path.is_file():
        say("transcribe", "Reusing saved transcript")
        transcript = load_transcript(transcript_path)
    else:
        say("transcribe", f"Transcribing locally (whisper '{settings.whisper_model}')")
        transcript = transcribe(video, work, settings.whisper_model, options.language)
        save_transcript(transcript, transcript_path)

    say("plan", "Choosing clips with OpenRouter")
    clips = plan_clips(
        transcript["segments"], settings,
        min_len=options.min_len, max_len=options.max_len, max_clips=options.max_clips,
    )
    (out / "plan.json").write_text(
        json.dumps([c.to_dict() for c in clips], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not clips:
        raise NoClipsFound("No suitable clips found. Try a longer video or a wider --min-len/--max-len.")

    wm_text = settings.watermark_text if options.watermark_text is None else options.watermark_text
    render_opts = RenderOptions(
        aspect=options.aspect,
        captions=options.captions,
        caption_position=options.caption_position,
        watermark=make_watermark(wm_text, options.watermark_position, options.watermark_opacity),
        split_layout=options.split_layout,
    )

    all_words = [w for seg in transcript["segments"] for w in seg["words"]]
    result = PipelineResult(out_dir=out)
    for i, clip in enumerate(clips, 1):
        say("render", f"Rendering clip {i}/{len(clips)}: {clip.title}")
        path = clips_dir / f"clip_{i:02d}_{_slug(clip.title)}.mp4"
        render_clip(video, clip, all_words, path, render_opts)
        result.clips.append({"path": str(path), **clip.to_dict()})
    say("done", f"{len(result.clips)} clip(s) in {clips_dir}")
    return result
