#!/usr/bin/env python3
"""Narration synthesis with word-level timing.

Primary engine is edge-tts: free, no API key, and its Mandarin voices are the
best you can get without paying. Crucially it streams back WordBoundary events,
which is what lets us cut subtitles that land exactly on the spoken words
instead of guessing from character counts.

When the network is unavailable (offline, corporate proxy, CI) we fall back to a
silent track with estimated timing. That keeps `build_video.py` runnable so you
can still review pacing and layout -- the video is just mute. The marks file
records which engine was used so downstream steps can warn about it.

Usage:
    python3 tts.py --text "你好世界" --out shot01.mp3 --marks shot01.json
    python3 tts.py --text-file script.txt --voice zh-CN-YunxiNeural --rate +10%
    python3 tts.py --list-voices zh
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

TICKS_PER_SECOND = 10_000_000  # edge-tts reports offsets in 100-nanosecond ticks

# Rough speaking rates used only by the offline fallback, in units per second.
CJK_CHARS_PER_SECOND = 4.6
LATIN_WORDS_PER_SECOND = 2.9


def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿" or "぀" <= ch <= "ヿ"


def estimate_duration(text: str) -> float:
    """Estimate how long `text` takes to read aloud, for the offline fallback."""
    cjk = sum(1 for ch in text if _is_cjk(ch))
    latin_words = len(re.findall(r"[A-Za-z0-9]+", text))
    pauses = 0.22 * len(re.findall(r"[，,。.！!？?；;：:、\n]", text))
    seconds = cjk / CJK_CHARS_PER_SECOND + latin_words / LATIN_WORDS_PER_SECOND + pauses
    return max(0.8, round(seconds, 3))


def split_units(text: str) -> list[str]:
    """Split into the smallest units we can time: CJK chars and latin words."""
    units, buf = [], ""
    for ch in text:
        if _is_cjk(ch):
            if buf.strip():
                units.append(buf.strip())
            buf = ""
            units.append(ch)
        elif ch.isspace() or ch in "，,。.！!？?；;：:、":
            if buf.strip():
                units.append(buf.strip())
            buf = ""
        else:
            buf += ch
    if buf.strip():
        units.append(buf.strip())
    return units


def audio_duration(path: Path) -> float:
    """Read the real duration off the encoded file; ffprobe is the source of truth."""
    if not shutil.which("ffprobe"):
        return 0.0
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True,
    )
    try:
        return round(float(out.stdout.strip()), 3)
    except ValueError:
        return 0.0


async def _edge_synthesize(text: str, out_path: Path, voice: str,
                           rate: str, volume: str, pitch: str) -> dict:
    import edge_tts  # imported lazily so the fallback path works without it

    communicate = edge_tts.Communicate(text, voice, rate=rate, volume=volume, pitch=pitch)
    words: list[dict] = []
    audio_bytes = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            start = chunk["offset"] / TICKS_PER_SECOND
            words.append({
                "start": round(start, 3),
                "end": round(start + chunk["duration"] / TICKS_PER_SECOND, 3),
                "text": chunk["text"],
            })
    if not audio_bytes:
        raise RuntimeError("edge-tts returned no audio")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(bytes(audio_bytes))
    return {"engine": "edge-tts", "words": words}


def _silent_fallback(text: str, out_path: Path, reason: str) -> dict:
    """Produce a silent track of the estimated length with evenly spread marks.

    Evenly spreading is obviously wrong at the millisecond level, but it keeps
    subtitles roughly in sync so a layout review is still meaningful.
    """
    duration = estimate_duration(text)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
         "-i", "anullsrc=channel_layout=stereo:sample_rate=24000",
         "-t", f"{duration:.3f}", "-c:a", "libmp3lame", "-q:a", "9", str(out_path)],
        check=True,
    )
    units = split_units(text) or [text]
    step = duration / len(units)
    words = [
        {"start": round(i * step, 3), "end": round((i + 1) * step, 3), "text": u}
        for i, u in enumerate(units)
    ]
    return {"engine": "silent-fallback", "fallback_reason": reason, "words": words}


def synthesize(text: str, out_path: Path, voice: str = "zh-CN-XiaoxiaoNeural",
               rate: str = "+0%", volume: str = "+0%", pitch: str = "+0Hz",
               allow_fallback: bool = True) -> dict:
    """Synthesize `text` to `out_path`, returning a marks dict.

    Marks: {engine, voice, duration, words:[{start,end,text}]} with times in
    seconds relative to the start of this clip.
    """
    text = text.strip()
    if not text:
        raise ValueError("empty narration text")
    try:
        result = asyncio.run(_edge_synthesize(text, out_path, voice, rate, volume, pitch))
    except Exception as exc:  # network, proxy, service change, missing package
        if not allow_fallback:
            raise
        print(f"  [tts] edge-tts unavailable ({type(exc).__name__}: {exc}); "
              f"using silent fallback", file=sys.stderr)
        result = _silent_fallback(text, out_path, f"{type(exc).__name__}: {exc}")

    duration = audio_duration(out_path)
    if not duration and result["words"]:
        duration = result["words"][-1]["end"]
    result.update({"voice": voice, "rate": rate, "text": text,
                   "duration": round(duration, 3)})
    return result


async def _list_voices(prefix: str) -> None:
    import edge_tts
    for v in await edge_tts.list_voices():
        if v["ShortName"].lower().startswith(prefix.lower()):
            tags = ", ".join(v.get("VoiceTag", {}).get("VoicePersonalities", []) or [])
            print(f"{v['ShortName']:<34} {v['Gender']:<8} {tags}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text")
    ap.add_argument("--text-file")
    ap.add_argument("--out", help="output mp3 path")
    ap.add_argument("--marks", help="output JSON path for word timings")
    ap.add_argument("--voice", default="zh-CN-XiaoxiaoNeural")
    ap.add_argument("--rate", default="+0%")
    ap.add_argument("--volume", default="+0%")
    ap.add_argument("--pitch", default="+0Hz")
    ap.add_argument("--no-fallback", action="store_true",
                    help="fail instead of writing a silent track")
    ap.add_argument("--list-voices", metavar="PREFIX", nargs="?", const="",
                    help="list voices whose short name starts with PREFIX (e.g. zh-CN)")
    args = ap.parse_args()

    if args.list_voices is not None:
        asyncio.run(_list_voices(args.list_voices))
        return 0

    text = args.text
    if args.text_file:
        text = Path(args.text_file).read_text(encoding="utf-8")
    if not text or not args.out:
        ap.error("--text/--text-file and --out are required")

    marks = synthesize(text, Path(args.out), args.voice, args.rate, args.volume,
                       args.pitch, allow_fallback=not args.no_fallback)
    if args.marks:
        Path(args.marks).write_text(json.dumps(marks, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print(json.dumps({k: v for k, v in marks.items() if k != "words"},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
