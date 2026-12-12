"""Local speech-to-text with faster-whisper (free, runs on CPU)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path


def decode_audio(video: Path):
    """Decode to 16 kHz mono float32 with FFmpeg, so faster-whisper never needs PyAV to open files."""
    import numpy as np

    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(video),
         "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg could not read audio: {proc.stderr.decode(errors='replace')[-400:]}")
    audio = np.frombuffer(proc.stdout, dtype=np.float32)
    if audio.size == 0:
        raise RuntimeError("The video has no audio track to transcribe.")
    return audio


def transcribe(video: Path, workdir: Path, model_name: str = "base", language: str | None = None,
               check=lambda: None) -> dict:
    """Return {"language", "duration", "segments": [{"id","start","end","text","words":[...]}]}."""
    from faster_whisper import WhisperModel  # lazy: heavy import

    workdir.mkdir(parents=True, exist_ok=True)
    audio = decode_audio(video)

    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    raw_segments, info = model.transcribe(audio, word_timestamps=True, vad_filter=True, language=language)
    segments = []
    for i, seg in enumerate(raw_segments):
        check()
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
