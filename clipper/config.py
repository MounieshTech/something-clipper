"""Settings loaded from environment variables (and an optional .env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_MODELS = [
    "google/gemma-4-26b-a4b-it:free",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
]


def load_env(path: str | Path = ".env") -> None:
    """Minimal .env loader. Real environment variables always win."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass
class Settings:
    api_key: str = ""
    models: list[str] = field(default_factory=lambda: list(DEFAULT_MODELS))
    review_models: list[str] = field(default_factory=list)  # empty: use the picking models, reversed
    analysis_models: list[str] = field(default_factory=list)  # whole-video analysis; empty: use `models`
    whisper_model: str = "base"
    watermark_text: str = "clipsome"
    base_url: str = "https://openrouter.ai/api/v1"

    def models_for(self, role: str) -> list[str]:
        """Return the model preference list for a pipeline role ('analysis', 'review', 'pick')."""
        if role == "analysis":
            return list(self.analysis_models or self.models)
        if role == "review":
            return list(self.review_models or reversed(self.models))
        return list(self.models)


def get_settings() -> Settings:
    load_env()
    models = [m.strip() for m in os.environ.get("OPENROUTER_MODELS", "").split(",") if m.strip()]
    review = [m.strip() for m in os.environ.get("REVIEW_MODELS", "").split(",") if m.strip()]
    analysis = [m.strip() for m in os.environ.get("ANALYSIS_MODELS", "").split(",") if m.strip()]
    return Settings(
        api_key=os.environ.get("OPENROUTER_API_KEY", "").strip(),
        models=models or list(DEFAULT_MODELS),
        review_models=review,
        analysis_models=analysis,
        whisper_model=os.environ.get("WHISPER_MODEL", "base").strip() or "base",
        watermark_text=os.environ.get("WATERMARK_TEXT", "clipsome").strip(),
    )
