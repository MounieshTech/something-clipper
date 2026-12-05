"""Local speech-to-text with faster-whisper (free, runs on CPU)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def extract_audio(video: Path, wav: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
        check=True,
        capture_output=True,
    )


def transcribe(video: Path, workdir: Path, model_name: str = "base", language: str | None = None) -> dict:
    """Return {"language", "duration", "segments": [{"id","start","end","text","words":[...]}]}."""
    from faster_whisper import WhisperModel  # lazy: heavy import

    workdir.mkdir(parents=True, exist_ok=True)
    wav = workdir / "audio.wav"
    extract_audio(video, wav)

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    raw_segments, info = model.transcribe(
        str(wav), word_timestamps=True, vad_filter=True, language=language
    )
    segments = []
    for i, seg in enumerate(raw_segments):
        words = [
            {"start": float(w.start), "end": float(w.end), "word": w.word.strip()}
            for w in (seg.words or [])
            if w.word.strip()
        ]
        segments.append(
            {"id": i, "start": float(seg.start), "end": float(seg.end), "text": seg.text.strip(), "words": words}
        )
    return {"language": info.language, "duration": float(info.duration), "segments": segments}


def save_transcript(transcript: dict, path: Path) -> None:
    path.write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")


def load_transcript(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
