#!/usr/bin/env python3
"""Turn word-level TTS timings into readable subtitle lines, then into ASS/SRT.

Two ideas drive this module:

1. Break on meaning, not on a fixed clock. Viewers read a whole clause at once,
   so we prefer to cut at punctuation and only fall back to a width limit when a
   clause runs long. A line that splits mid-phrase reads badly even if perfectly
   timed.
2. Measure width in visual columns, not characters. One CJK glyph is about twice
   as wide as a latin one, so mixed 中文 + English lines need weighted counting
   or they overflow the frame.

ASS is the burn-in format because it gives real control over font, outline and
vertical margin -- the things that decide whether subtitles look designed or
look like an afterthought. SRT is written alongside for platforms that want a
separate caption file.
"""

from __future__ import annotations

import re
from pathlib import Path

# Punctuation that ends a thought (hard break) vs. one that merely pauses it.
HARD_STOPS = "。．.!！?？\n"
SOFT_STOPS = "，,、；;：:—"
ALL_STOPS = HARD_STOPS + SOFT_STOPS


def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿" or "぀" <= ch <= "ヿ"


def visual_width(text: str) -> float:
    """Width in 'CJK columns': a Chinese glyph is 1.0, a latin character 0.5."""
    return sum(1.0 if _is_cjk(ch) else 0.5 for ch in text)


def group_words(words: list[dict], source_text: str = "", max_width: float = 18.0,
                max_duration: float = 6.0, min_duration: float = 0.9) -> list[dict]:
    """Group timed word units into subtitle cues.

    `source_text` is the original narration. We walk it in parallel with the
    timed units so we know where the punctuation was -- edge-tts drops
    punctuation from its WordBoundary events, and without it every break would
    be arbitrary.
    """
    if not words:
        return []

    stop_after = _punctuation_map(words, source_text)

    cues: list[dict] = []
    cur: list[dict] = []
    for i, w in enumerate(words):
        cur.append(w)
        width = visual_width("".join(x["text"] for x in cur))
        span = cur[-1]["end"] - cur[0]["start"]
        hard, soft = stop_after.get(i, (False, False))

        should_break = (
            hard
            or (soft and width >= max_width * 0.40)
            or width >= max_width
            or span >= max_duration
        )
        if should_break:
            cues.append(_make_cue(cur))
            cur = []
    if cur:
        cues.append(_make_cue(cur))

    return _tidy(cues, min_duration)


def _make_cue(units: list[dict]) -> dict:
    # TTS word boundaries arrive without whitespace, so spacing is rebuilt here:
    # two latin/digit tokens get a space between them, CJK joins seamlessly.
    text = ""
    for u in units:
        token = u["text"]
        if text and _needs_space(text[-1], token[0]):
            text += " "
        text += token
    return {"start": units[0]["start"], "end": units[-1]["end"], "text": text.strip()}


def _needs_space(prev: str, nxt: str) -> bool:
    latin = lambda ch: ch.isascii() and (ch.isalnum() or ch in ")%\"'")
    latin_start = lambda ch: ch.isascii() and (ch.isalnum() or ch in "([$\"'")
    return latin(prev) and latin_start(nxt)


def _punctuation_map(words: list[dict], source_text: str) -> dict[int, tuple[bool, bool]]:
    """Map word index -> (hard_stop_follows, soft_stop_follows)."""
    result: dict[int, tuple[bool, bool]] = {}
    if not source_text:
        return result
    pos = 0
    for i, w in enumerate(words):
        token = w["text"]
        found = source_text.find(token, pos)
        if found < 0:
            continue
        pos = found + len(token)
        trailing = ""
        j = pos
        while j < len(source_text) and (source_text[j] in ALL_STOPS or source_text[j].isspace()):
            trailing += source_text[j]
            j += 1
        if trailing:
            result[i] = (any(c in HARD_STOPS for c in trailing),
                         any(c in SOFT_STOPS for c in trailing))
    return result


def _tidy(cues: list[dict], min_duration: float) -> list[dict]:
    """Drop empties and stretch cues that would flash by too fast to read."""
    out = []
    for c in cues:
        if not c["text"]:
            continue
        if c["end"] - c["start"] < min_duration:
            c["end"] = c["start"] + min_duration
        if out and c["start"] < out[-1]["end"]:
            out[-1]["end"] = c["start"]  # never let two cues overlap
        out.append(c)
    return out


def strip_punctuation(cues: list[dict]) -> list[dict]:
    """Short-form video subtitles usually read cleaner without trailing marks."""
    for c in cues:
        c["text"] = c["text"].strip(ALL_STOPS + " ")
    return [c for c in cues if c["text"]]


def wrap_line(text: str, max_width: float) -> str:
    """Wrap into at most two lines; more than two covers too much of the frame."""
    if visual_width(text) <= max_width:
        return text
    target = visual_width(text) / 2
    best_i, best_delta = len(text) // 2, 1e9
    for i in range(1, len(text)):
        delta = abs(visual_width(text[:i]) - target)
        if text[i - 1] in ALL_STOPS or text[i] == " " or text[i - 1] == " ":
            delta -= 1.5  # prefer breaking at a natural pause
        elif text[i - 1].isascii() and text[i].isascii():
            delta += 3.0  # never split inside an English word if any alternative exists
        if delta < best_delta:
            best_delta, best_i = delta, i
    return text[:best_i].strip() + r"\N" + text[best_i:].strip()


def hex_to_ass(color: str, alpha: int = 0) -> str:
    """#RRGGBB -> &HAABBGGRR. ASS stores colours reversed with alpha first."""
    c = color.lstrip("#")
    if len(c) == 8:  # #RRGGBBAA
        alpha = 255 - int(c[6:8], 16)
        c = c[:6]
    r, g, b = c[0:2], c[2:4], c[4:6]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def _ass_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _srt_time(t: float) -> str:
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"


def write_ass(cues: list[dict], path: Path, width: int, height: int,
              style: dict | None = None) -> Path:
    s = {
        "font": "Noto Sans CJK SC",
        "size": 54,
        "color": "#FFFFFF",
        "outline_color": "#000000",
        "outline": 3.0,
        "shadow": 0.0,
        "bold": 1,
        "alignment": 2,          # 2 = bottom-centre in ASS numbering
        "margin_v": 180,
        "margin_h": 70,
        "max_width": 18.0,
        "back_color": "#000000",
        "border_style": 1,       # 1 = outline+shadow, 3 = opaque box
    }
    s.update(style or {})

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{s['font']},{s['size']},{hex_to_ass(s['color'])},{hex_to_ass(s['color'])},{hex_to_ass(s['outline_color'])},{hex_to_ass(s['back_color'], 128)},{s['bold']},0,0,0,100,100,0,0,{s['border_style']},{s['outline']},{s['shadow']},{s['alignment']},{s['margin_h']},{s['margin_h']},{s['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [
        f"Dialogue: 0,{_ass_time(c['start'])},{_ass_time(c['end'])},Default,,0,0,0,,"
        f"{wrap_line(c['text'], s['max_width'])}"
        for c in cues
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_srt(cues: list[dict], path: Path) -> Path:
    blocks = [
        f"{i}\n{_srt_time(c['start'])} --> {_srt_time(c['end'])}\n{c['text']}\n"
        for i, c in enumerate(cues, 1)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


if __name__ == "__main__":
    import argparse, json
    ap = argparse.ArgumentParser(description="Build subtitles from a marks JSON file")
    ap.add_argument("marks", help="JSON produced by tts.py")
    ap.add_argument("--ass"), ap.add_argument("--srt")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--max-width", type=float, default=18.0)
    a = ap.parse_args()
    m = json.loads(Path(a.marks).read_text(encoding="utf-8"))
    cues = strip_punctuation(group_words(m["words"], m.get("text", ""), a.max_width))
    if a.ass:
        write_ass(cues, Path(a.ass), a.width, a.height, {"max_width": a.max_width})
    if a.srt:
        write_srt(cues, Path(a.srt))
    print(json.dumps(cues, ensure_ascii=False, indent=2))
