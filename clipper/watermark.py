"""Text watermark settings. Drawn through the same ASS file as the captions, so there
is no extra encoding pass and no font-path escaping problems on Windows."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_WATERMARK = "clipsome"

# ASS numpad alignment codes
POSITIONS = {
    "top-left": 7,
    "top-center": 8,
    "top-right": 9,
    "bottom-left": 1,
    "bottom-center": 2,
    "bottom-right": 3,
}


@dataclass
class Watermark:
    text: str = DEFAULT_WATERMARK
    position: str = "top-right"
    opacity: float = 0.7  # 0 = invisible, 1 = solid
    size: float = 0.032  # font size as a fraction of the shorter video side

    def __post_init__(self) -> None:
        if self.position not in POSITIONS:
            raise ValueError(f"Unknown watermark position '{self.position}'. Use one of: {', '.join(POSITIONS)}")
        self.opacity = max(0.0, min(1.0, float(self.opacity)))

    @property
    def alignment(self) -> int:
        return POSITIONS[self.position]

    @property
    def alpha_hex(self) -> str:
        """ASS alpha: 00 = opaque, FF = transparent."""
        return f"{int(round((1.0 - self.opacity) * 255)):02X}"


def make_watermark(text: str | None, position: str = "top-right", opacity: float = 0.7) -> Watermark | None:
    """None or empty text means no watermark."""
    if text is None or not text.strip():
        return None
    return Watermark(text=text.strip(), position=position, opacity=opacity)
