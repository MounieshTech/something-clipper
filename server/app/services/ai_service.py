"""AI helpers for transcription, viral title/description generation, with deterministic fallbacks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx


def build_transcript(
    source_path: Path,
    duration: float,
    title: str,
) -> tuple[str, list[dict[str, float | str]]]:
    """Use faster-whisper when installed; otherwise emit timed placeholder segments."""
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        model = WhisperModel("tiny", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(source_path), word_timestamps=True)
        words: list[dict[str, float | str]] = []
        full_parts: list[str] = []
        for seg in segments:
            full_parts.append(seg.text.strip())
            if seg.words:
                for w in seg.words:
                    words.append(
                        {
                            "word": w.word.strip(),
                            "start": round(float(w.start), 2),
                            "end": round(float(w.end), 2),
                        }
                    )
        if words:
            return " ".join(full_parts).strip(), words
    except Exception:  # noqa: BLE001
        pass

    sample_phrases = [
        f"Breaking down {title}",
        "and why the pacing matters",
        "from the very first second",
        "to keep viewers watching.",
    ]
    words: list[dict[str, float | str]] = []
    tokens = " ".join(sample_phrases).split()
    step = max(0.3, duration / max(1, len(tokens)))
    cursor = 0.0
    while cursor < duration:
        for tok in tokens:
            if cursor >= duration:
                break
            end = min(duration, round(cursor + step, 2))
            words.append({"word": tok, "start": round(cursor, 2), "end": end})
            cursor = end
    return " ".join(str(w["word"]) for w in words[:48]), words


async def generate_studio_titles(
    topic: str,
    transcript_excerpt: str,
    tone: str,
    gemini_api_key: str | None,
) -> tuple[list[str], str, list[str], str]:
    """Generate YouTube/Shorts titles via Gemini when configured, else heuristic templates."""
    clean_topic = (topic or "Short Video Highlights").strip()
    if gemini_api_key:
        prompt = (
            f"Generate 5 short punchy {tone} YouTube/Shorts titles, a concise 2-sentence description, "
            f"and 6 lowercase tags as JSON with keys: titles (list[str]), description (str), tags (list[str]). "
            f"Topic: {clean_topic}. Transcript excerpt: {transcript_excerpt[:1200]}"
        )
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"gemini-2.0-flash:generateContent?key={gemini_api_key}"
        )
        body: dict[str, Any] = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, json=body)
                if resp.is_success:
                    data = resp.json()
                    raw = data["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = json.loads(raw)
                    titles = [str(t) for t in parsed.get("titles", [])][:5]
                    desc = str(parsed.get("description", ""))
                    tags = [str(t) for t in parsed.get("tags", [])][:8]
                    if titles:
                        return titles, desc, tags, "gemini"
        except Exception:  # noqa: BLE001
            pass

    if tone == "educational":
        titles = [
            f"How {clean_topic} Works (Step-by-Step)",
            f"3 Key Lessons From {clean_topic}",
            f"What Most People Miss About {clean_topic}",
            f"The Real Breakdown Behind {clean_topic}",
            f"{clean_topic}: Explained in 60 Seconds",
        ]
    elif tone == "bold":
        titles = [
            f"Stop Ignoring This in {clean_topic}",
            f"Why {clean_topic} Changes Everything",
            f"The Hard Truth About {clean_topic}",
            f"Nobody Talks About This Part of {clean_topic}",
            f"{clean_topic} Was Never About What You Think",
        ]
    else:
        titles = [
            f"Best Moment From {clean_topic}",
            f"Wait Until You Hear This Take on {clean_topic}",
            f"{clean_topic} — Top Highlight Clip",
            f"Why Everyone Is Talking About {clean_topic}",
            f"The Exact Moment {clean_topic} Clicked",
        ]

    description = (
        f"Highlights and key takeaways from {clean_topic}. "
        f"Clipped and reframed in vertical format for Shorts, Reels, and TikTok."
    )
    slug_words = [w.strip("#.,!?").lower() for w in clean_topic.split() if len(w) > 2][:4]
    tags = list(dict.fromkeys([*slug_words, "shorts", "clips", "highlights"]))
    return titles, description, tags, "heuristic"
