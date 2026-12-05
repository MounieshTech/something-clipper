"""Word-level karaoke captions as an ASS subtitle file (burned in by FFmpeg/libass)."""

from __future__ import annotations


def ass_time(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape(word: str) -> str:
    return word.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_words(words: list[dict], max_words: int = 3, max_gap: float = 0.8, max_chars: int = 16) -> list[list[dict]]:
    """Split words into short on-screen lines."""
    lines: list[list[dict]] = []
    current: list[dict] = []
    chars = 0
    for w in words:
        too_long = current and (len(current) >= max_words or chars + len(w["word"]) + 1 > max_chars)
        big_gap = current and (w["start"] - current[-1]["end"] > max_gap)
        if too_long or big_gap:
            lines.append(current)
            current, chars = [], 0
        current.append(w)
        chars += len(w["word"]) + 1
    if current:
        lines.append(current)
    return lines


def build_ass(
    words: list[dict],
    clip_start: float,
    clip_end: float,
    width: int,
    height: int,
    font: str = "Arial",
    uppercase: bool = True,
) -> str:
    """Build an ASS document with times relative to the start of the clip."""
    in_clip = [w for w in words if w["end"] > clip_start and w["start"] < clip_end]
    font_size = max(24, int(min(width, height) * 0.06))
    outline = max(2, int(height * 0.004))
    margin_v = int(height * 0.14) if height > width else int(height * 0.08)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\n"
        f"PlayResY: {height}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        # Karaoke: SecondaryColour (white) = not yet spoken, PrimaryColour (yellow) = spoken.
        f"Style: Default,{font},{font_size},&H0000FFFF,&H00FFFFFF,&H00000000,&H64000000,"
        f"-1,0,0,0,100,100,0,0,1,{outline},2,2,60,60,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    for line in group_words(in_clip):
        line_start = max(0.0, line[0]["start"] - clip_start)
        line_end = max(line_start + 0.1, min(clip_end, line[-1]["end"]) - clip_start)
        parts = []
        for i, w in enumerate(line):
            nxt = line[i + 1]["start"] if i + 1 < len(line) else w["end"]
            centis = max(1, int(round((nxt - w["start"]) * 100)))
            text = _escape(w["word"])
            parts.append(f"{{\\kf{centis}}}{text.upper() if uppercase else text}")
        events.append(
            f"Dialogue: 0,{ass_time(line_start)},{ass_time(line_end)},Default,,0,0,0,,{' '.join(parts)}"
        )
    return header + "\n".join(events) + "\n"
