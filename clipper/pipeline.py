"""The whole job, as an object a command line, a web backend or a test can drive.

    session = ClipSession("talk.mp4", PipelineOptions(out_dir=Path("out")), settings, progress=print)
    session.prepare()                 # download + transcribe, once
    new = session.make_clips()        # a round of clips
    more = session.make_clips()       # another round: different moments, numbering continues
    session.cleanup()                 # delete everything except the finished clips

`run_pipeline(...)` does prepare + one round, for callers that want a single call.
`progress(stage, message)` is called as work proceeds (stages: download, transcribe,
plan, render, done).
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

# Files the program writes next to each finished clip; removed by cleanup(), the .mp4 is kept.
CLIP_SIDE_SUFFIXES = (".ass", ".layout.json", ".ffmpeg.log")


class NoClipsFound(RuntimeError):
    pass


@dataclass
class PipelineOptions:
    out_dir: Path = Path("out")
    aspect: str = "9:16"
    min_len: float = 20.0
    max_len: float = 60.0
    max_clips: int | None = None  # None: automatic, about one clip per 4 minutes of video
    min_score: float = 6.0  # quality bar (0-10) a clip must reach after review
    review: bool = True  # have a second model review the chosen clips
    language: str | None = None
    reuse_transcript: bool = False
    captions: bool = True
    caption_position: str = "bottom"
    watermark_text: str | None = None  # None -> use the setting; "" -> no watermark
    watermark_position: str = "top-right"
    watermark_opacity: float = 0.7
    split_layout: bool = True
    focus: str = "speaker"  # "speaker" or "pair"
    analysis: bool = True  # read the whole video first and clip topic by topic
    subtitles: str = "keep"  # "auto": find and cover burned-in subtitles (experimental, can box the wrong area); "keep"/"off": leave the picture alone


@dataclass
class PipelineResult:
    out_dir: Path
    clips: list[dict] = field(default_factory=list)  # {"path","title","start","end","score","reason"}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "clip"


def _is_inside(path: Path, folder: Path) -> bool:
    try:
        path.resolve().relative_to(folder.resolve())
        return True
    except (ValueError, OSError):
        return False


class ClipSession:
    def __init__(
        self,
        source: str,
        options: PipelineOptions,
        settings: Settings,
        progress: Progress | None = None,
    ) -> None:
        self.source = source
        self.options = options
        self.settings = settings
        self._say: Progress = progress or (lambda stage, message: None)
        self.out = options.out_dir
        self.work = self.out / "work"
        self.clips_dir = self.out / "clips"
        self.video: Path | None = None
        self.check_cancel: Callable[[], None] = lambda: None  # may raise to stop the work
        self.transcript: dict | None = None
        self.clips: list[dict] = []  # every clip made in this session, all rounds
        self.context = ""  # title / channel / description of the video, if we have them
        self.overview = None  # whole-video analysis (clipper.overview.Overview)
        self._sub_regions: list | None = None  # burned-in subtitle bands (found once)

    # ---- one-time preparation -------------------------------------------------
    def prepare(self) -> None:
        from clipper.download import fetch_source
        from clipper.transcribe import load_transcript, save_transcript, transcribe

        self.out.mkdir(parents=True, exist_ok=True)
        self._say("download", "Getting video")
        self.video = fetch_source(self.source, self.work)

        transcript_path = self.out / "transcript.json"
        if self.options.reuse_transcript and transcript_path.is_file():
            self._say("transcribe", "Reusing saved transcript")
            self.transcript = load_transcript(transcript_path)
        else:
            self._say("transcribe", f"Transcribing locally (whisper '{self.settings.whisper_model}')")
            self.transcript = transcribe(self.video, self.work, self.settings.whisper_model, self.options.language,
                                         check=self.check_cancel)
            save_transcript(self.transcript, transcript_path)
        self.context = self._load_context()
        self._run_analysis()

    def _run_analysis(self) -> None:
        """Complete analysis of the whole video (cached in analysis.json). Never fatal:
        if no model can do it, clipping falls back to plain time windows."""
        from clipper.overview import analyze_video, load_overview, save_overview

        self.overview = None
        if not self.options.analysis:
            return
        path = self.out / "analysis.json"
        try:
            if self.options.reuse_transcript and path.is_file():
                self._say("analyze", "Reusing saved video analysis")
                self.overview = load_overview(path)
            else:
                self.overview = analyze_video(
                    self.transcript["segments"], self.settings, self.context,
                    log=lambda m: self._say("analyze", m))
                save_overview(self.overview, path)
        except Exception as exc:
            self._say("analyze", f"Video analysis unavailable ({exc}); using time windows instead")
            self.overview = None
            return
        ov = self.overview
        self._say("analyze", f"About: {ov.summary or '(no summary)'} — {len(ov.topics)} topic(s)")

    def _load_context(self) -> str:
        info_path = self.work / "info.json"
        if not info_path.is_file():
            return ""
        try:
            info = json.loads(info_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        lines = []
        if info.get("title"):
            lines.append(f"Title: {info['title']}")
        channel = info.get("channel") or info.get("uploader")
        if channel:
            lines.append(f"Channel: {channel}")
        if info.get("description"):
            lines.append(f"Description: {str(info['description'])[:900]}")
        return "\n".join(lines)

    def _subtitle_regions(self) -> list:
        """Burned-in subtitle bands, found once per video. Never fatal: no OCR means no covering."""
        if self.options.subtitles != "auto" or self.options.aspect != "9:16":
            return []
        if self._sub_regions is None:
            from clipper.subtitles import detect_burned_in

            try:
                duration = float(self.transcript["segments"][-1]["end"]) if self.transcript["segments"] else 0.0
                self._sub_regions = detect_burned_in(
                    self.video, duration, progress=lambda m: self._say("plan", m))
            except Exception as exc:  # missing rapidocr, unreadable video...
                self._say("plan", f"Skipping subtitle check ({exc})")
                self._sub_regions = []
            if self._sub_regions:
                self._say("plan", f"Hiding {len(self._sub_regions)} burned-in subtitle area(s)")
        return self._sub_regions

    # ---- a round of clips -------------------------------------------------------
    def _next_clip_number(self) -> int:
        """Continue after the highest clip_NN already in the folder, so nothing is overwritten."""
        highest = 0
        if self.clips_dir.is_dir():
            for f in self.clips_dir.iterdir():
                m = re.match(r"clip_(\d+)_", f.name)
                if m:
                    highest = max(highest, int(m.group(1)))
        return highest + 1

    def make_clips(self) -> list[dict]:
        """Pick and render a new round. Moments already used in earlier rounds are skipped.
        Raises NoClipsFound if nothing suitable is left."""
        from clipper.planner import plan_clips
        from clipper.render import render_clip

        if self.video is None or self.transcript is None:
            raise RuntimeError("Call prepare() first")
        opts = self.options

        context, windows = self.context, None
        if self.overview and self.overview.topics:
            from clipper.overview import topic_windows

            windows = topic_windows(self.overview, self.transcript["segments"])
            context = "\n".join(x for x in (self.context, self.overview.context_text()) if x)
        self._say("plan", "Choosing clips with OpenRouter")
        used = [(c["start"], c["end"]) for c in self.clips]
        planned = plan_clips(
            self.transcript["segments"], self.settings,
            min_len=opts.min_len, max_len=opts.max_len, max_clips=opts.max_clips,
            exclude=used or None, context=context, windows=windows, min_score=opts.min_score, review=opts.review,
            log=lambda message: self._say("plan", message),
        )
        if not planned:
            raise NoClipsFound(
                "No suitable clips found. Try a longer video or a wider --min-len/--max-len."
                if not self.clips else "No more suitable clips found in this video."
            )

        cover = self._subtitle_regions()
        wm_text = self.settings.watermark_text if opts.watermark_text is None else opts.watermark_text
        render_opts = RenderOptions(
            aspect=opts.aspect,
            captions=opts.captions,
            caption_position=opts.caption_position,
            watermark=make_watermark(wm_text, opts.watermark_position, opts.watermark_opacity),
            split_layout=opts.split_layout,
            focus=opts.focus,
            cover_regions=cover,
        )
        all_words = [w for seg in self.transcript["segments"] for w in seg["words"]]

        number = self._next_clip_number()
        new: list[dict] = []
        for i, clip in enumerate(planned):
            self._say("render", f"Rendering clip {i + 1}/{len(planned)}: {clip.title}")
            path = self.clips_dir / f"clip_{number + i:02d}_{_slug(clip.title)}.mp4"
            render_clip(self.video, clip, all_words, path, render_opts)
            new.append({"path": str(path), **clip.to_dict()})
        self.clips.extend(new)

        (self.out / "plan.json").write_text(
            json.dumps([{k: v for k, v in c.items()} for c in self.clips], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        self._say("done", f"{len(new)} clip(s) in {self.clips_dir}")
        return new

    # ---- cleanup ----------------------------------------------------------------
    def cleanup(self) -> list[Path]:
        """Delete everything this program made except the finished clip videos:
        the downloaded source video, transcript, plan and the per-clip helper files.

        Safe by construction:
        - a video you gave as a file on your own disk is never touched; only a copy this
          program downloaded into its work folder is removed
        - only files with the program's own names are removed, never whole folders
          that might hold other things
        """
        removed: list[Path] = []

        def remove(path: Path) -> None:
            try:
                if path.is_file():
                    path.unlink()
                    removed.append(path)
            except OSError:
                pass

        if self.video is not None and _is_inside(self.video, self.work):
            remove(self.video)
        if self.work.is_dir():
            for pattern in ("source.*", "*.part", "*.ytdl", "audio.wav", "info.json"):
                for f in self.work.glob(pattern):
                    remove(f)
            try:
                self.work.rmdir()  # only succeeds if empty
            except OSError:
                pass

        for name in ("plan.json", "transcript.json", "analysis.json"):
            remove(self.out / name)

        if self.clips_dir.is_dir():
            for f in self.clips_dir.iterdir():
                if f.name.startswith("clip_") and f.name.endswith(CLIP_SIDE_SUFFIXES):
                    remove(f)
        return removed


def run_pipeline(
    source: str,
    options: PipelineOptions,
    settings: Settings,
    progress: Progress | None = None,
) -> PipelineResult:
    """prepare + one round of clips."""
    session = ClipSession(source, options, settings, progress)
    session.prepare()
    session.make_clips()
    return PipelineResult(out_dir=session.out, clips=list(session.clips))
