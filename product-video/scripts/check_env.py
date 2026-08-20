#!/usr/bin/env python3
"""Check that everything the renderer needs is present, and say how to fix it.

Run this first. Video rendering fails late and cryptically -- a missing CJK font
shows up as boxes only after a five-minute encode -- so it is worth thirty
seconds up front to learn that ffmpeg is missing or that TTS cannot reach the
network.

Usage:  python3 check_env.py [--tts]      (--tts makes a real synthesis call)
"""

from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
from pathlib import Path

OK, WARN, BAD = "✓", "!", "✗"

INSTALL = {
    "Darwin": {"ffmpeg": "brew install ffmpeg", "font": "macOS ships PingFang SC; nothing to do"},
    "Linux": {"ffmpeg": "sudo apt install ffmpeg   (or: dnf install ffmpeg)",
              "font": "sudo apt install fonts-noto-cjk"},
    "Windows": {"ffmpeg": "winget install Gyan.FFmpeg",
                "font": "Windows ships Microsoft YaHei; nothing to do"},
}


def hint(key: str) -> str:
    return INSTALL.get(platform.system(), INSTALL["Linux"]).get(key, "")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tts", action="store_true", help="also make a live TTS call")
    args = ap.parse_args()

    problems = 0

    # ---- ffmpeg
    if shutil.which("ffmpeg"):
        ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True)
        line = ver.stdout.splitlines()[0] if ver.stdout else "ffmpeg"
        print(f"{OK} {line.split('Copyright')[0].strip()}")
        filters = subprocess.run(["ffmpeg", "-hide_banner", "-filters"],
                                 capture_output=True, text=True).stdout
        for f in ("zoompan", "xfade", "subtitles", "drawtext"):
            if f" {f} " not in filters:
                print(f"{BAD} ffmpeg is missing the '{f}' filter -- install a full build")
                problems += 1
        if " sidechaincompress " not in filters:
            print(f"{WARN} no sidechaincompress: music will sit at a fixed level "
                  f"instead of ducking under the voice")
    else:
        print(f"{BAD} ffmpeg not found  ->  {hint('ffmpeg')}")
        problems += 1

    # ---- python packages
    for mod, pkg, why in (("PIL", "pillow", "composing product frames"),
                          ("edge_tts", "edge-tts", "voice-over")):
        try:
            __import__(mod)
            print(f"{OK} {pkg}")
        except ImportError:
            print(f"{BAD} {pkg} missing ({why})  ->  pip install {pkg}")
            problems += 1

    # ---- CJK font
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        from build_video import resolve_font
        file, family = resolve_font()
        print(f"{OK} CJK font: {family}  ({file})")
    except Exception:
        # Not fatal on its own: English-only videos render fine with any sans
        # face, and build_video only demands CJK when the storyboard contains
        # Chinese text. But flag it loudly -- Chinese subtitles need this.
        try:
            file, family = resolve_font(need_cjk=False)
            print(f"{WARN} no Chinese-capable font (English-only videos OK, "
                  f"will use {family}). For Chinese subtitles:  {hint('font')}")
        except Exception as exc:
            print(f"{BAD} no usable subtitle font at all: {exc}\n     ->  {hint('font')}")
            problems += 1

    # ---- live TTS
    if args.tts:
        try:
            import tempfile
            from tts import synthesize
            with tempfile.TemporaryDirectory() as td:
                marks = synthesize("测试。", Path(td) / "t.mp3", allow_fallback=False)
            print(f"{OK} edge-tts reachable ({marks['duration']}s test clip)")
        except Exception as exc:
            print(f"{WARN} edge-tts unreachable: {type(exc).__name__}. "
                  f"Renders will still run but the voice track will be silent. "
                  f"Check the network/proxy, or supply your own per-shot "
                  f'"audio" files in the storyboard.')

    print()
    print("Ready to render." if problems == 0
          else f"{problems} blocking problem(s) above -- fix them before rendering.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
