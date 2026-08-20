#!/usr/bin/env python3
"""Render a storyboard JSON into a finished, subtitled, narrated MP4.

The storyboard is the contract. Everything that decides how the video looks and
sounds lives in one JSON file, so iterating means editing that file and
re-running -- not rebuilding an ffmpeg command by hand. See
references/storyboard.md for the full schema.

Pipeline:
    narration text -> TTS + word timings  (cached, content-addressed)
    product photo  -> composed frame      (cached, optional)
    frame          -> moving clip         (Ken Burns, title overlay, cached)
    clips + audio  -> one ffmpeg pass     (xfade, BGM ducking, burnt subtitles)

Everything expensive is content-addressed in the work directory, so re-rendering
after a copy tweak only redoes the shots that actually changed. That matters:
video iteration dies when every small edit costs a full render.

Usage:
    python3 build_video.py storyboard.json
    python3 build_video.py storyboard.json --preview     # fast, low-res proof
    python3 build_video.py storyboard.json --dry-run     # timeline only
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import subtitles as sub_mod  # noqa: E402
import tts as tts_mod  # noqa: E402

ASPECTS = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080),
           "4:5": (1080, 1350), "3:4": (1080, 1440)}

AUTO_MOTIONS = ["zoom_in", "pan_right", "zoom_out", "pan_left"]

DEFAULTS = {
    "aspect": "9:16",
    "fps": 30,
    "supersample": 2,
    "crf": 20,
    "preset": "medium",
    "loudness": -16.0,
    "voice": {"name": "zh-CN-XiaoxiaoNeural", "rate": "+0%", "volume": "+0%", "pitch": "+0Hz"},
    "defaults": {
        "transition": "fade",
        "transition_duration": 0.5,
        "motion": "auto",
        "zoom_amount": 0.14,
        "lead_in": 0.25,
        "tail": 0.45,
        "min_duration": 2.0,
    },
    "subtitles": {
        "enabled": True,
        "size": 60,
        "color": "#FFFFFF",
        "outline_color": "#000000",
        "outline": 3.5,
        "bold": 1,
        "margin_v": 210,
        "margin_h": 70,
        "max_width": 16.0,
        "strip_punctuation": True,
    },
    "bgm": None,
    "frame_style": None,
}


# ---------------------------------------------------------------- utilities

class BuildError(Exception):
    pass


def run(cmd: list[str], cwd: Path | None = None) -> None:
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-25:])
        raise BuildError(f"ffmpeg failed ({proc.returncode}):\n{tail}\n\ncommand: {' '.join(cmd)}")


def digest(*parts) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
    return h.hexdigest()[:16]


def file_signature(path: Path) -> str:
    st = path.stat()
    return f"{path.name}:{st.st_size}:{int(st.st_mtime)}"


def deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        out[k] = deep_merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def esc(path: str) -> str:
    """Escape a path for use inside an ffmpeg filter argument."""
    return str(path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def has_filter(name: str) -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True)
    return f" {name} " in out.stdout


# Ranked by how a Chinese title actually wants to look: geometric sans first,
# bitmap fallbacks last. libass renders whatever it is handed, so the choice
# here is the whole typographic decision.
CJK_FAMILY_PREFERENCE = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Source Han Sans",
    "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Heiti SC",
    "Alibaba PuHuiTi", "HarmonyOS Sans SC", "SimHei", "Noto Sans CJK",
    "WenQuanYi Zen Hei", "Songti SC", "SimSun",
]

KNOWN_CJK_PATHS = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
]


def _fc_list_cjk() -> list[tuple[str, str]]:
    """(file, family) pairs for every installed face that covers Chinese."""
    if not shutil.which("fc-list"):
        return []
    out = subprocess.run(["fc-list", ":lang=zh", "--format", "%{file}\t%{family}\n"],
                         capture_output=True, text=True)
    seen, pairs = set(), []
    for line in out.stdout.splitlines():
        if "\t" not in line:
            continue
        file, family = line.split("\t", 1)
        family = family.split(",")[0].strip()
        if file and (file, family) not in seen and Path(file).exists():
            seen.add((file, family))
            pairs.append((file, family))
    return pairs


def _renders_cjk(path: str) -> bool:
    """Confirm the face has real glyphs for Chinese, not just a lang tag.

    fontconfig will happily hand back a Latin-only font, and a burnt-in subtitle
    of tofu boxes is a silent, total failure -- worth one cheap check here.
    """
    try:
        from PIL import ImageFont
    except ImportError:
        return True  # cannot verify; trust fontconfig rather than block the build
    for index in range(4):
        try:
            font = ImageFont.truetype(path, 48, index=index)
        except Exception:
            break
        try:
            if font.getmask("中").getbbox():
                return True
        except Exception:
            pass
    return False


def resolve_font(preferred: str | None = None, need_cjk: bool = True) -> tuple[str, str]:
    """Return (font_file, font_family) for the subtitle/title face.

    `preferred` may be a font file path or a family name from the storyboard.
    CJK coverage is only demanded when the storyboard actually contains CJK
    text (`need_cjk`) -- an English-only video renders fine on a machine with
    no Chinese fonts, and refusing to build there would be a false failure.
    """
    if preferred and Path(preferred).exists():
        return preferred, Path(preferred).stem

    candidates = _fc_list_cjk()
    candidates += [(p, Path(p).stem) for p in KNOWN_CJK_PATHS if Path(p).exists()]

    def rank(pair: tuple[str, str]) -> tuple[int, int]:
        _, family = pair
        if preferred and preferred.lower() in family.lower():
            return (-1, 0)
        for i, name in enumerate(CJK_FAMILY_PREFERENCE):
            if name.lower() in family.lower():
                return (0, i)
        return (1, 0)

    for file, family in sorted(candidates, key=rank):
        if _renders_cjk(file):
            return file, family

    if not need_cjk:
        # Any solid sans face will do for latin-only text; ask fontconfig.
        if shutil.which("fc-match"):
            for query in ([preferred] if preferred else []) + ["sans-serif:style=Bold", "sans-serif"]:
                out = subprocess.run(["fc-match", "-f", "%{file}\t%{family}", query],
                                     capture_output=True, text=True)
                if out.returncode == 0 and "\t" in out.stdout:
                    file, family = out.stdout.split("\t", 1)
                    if file and Path(file).exists():
                        return file, family.split(",")[0].strip()

    raise BuildError(
        "No font with Chinese glyph coverage was found, and the storyboard "
        "contains Chinese text. Install one (Ubuntu: sudo apt install fonts-noto-cjk | "
        "macOS ships PingFang | Windows ships Microsoft YaHei) "
        "or set \"font\" in the storyboard to a .ttf/.otf/.ttc path."
    )


def storyboard_has_cjk(shots: list[dict]) -> bool:
    """Does any narration or on-screen text actually need CJK glyphs?"""
    def any_cjk(value) -> bool:
        if isinstance(value, str):
            return any("一" <= ch <= "鿿" or "぀" <= ch <= "ヿ" for ch in value)
        if isinstance(value, dict):
            return any(any_cjk(v) for v in value.values())
        return False
    return any(any_cjk(s.get("narration")) or any_cjk(s.get("text")) for s in shots)


# ---------------------------------------------------------------- filters

def motion_chain(kind: str, idx: int, frames: int, cfg: dict, w: int, h: int, ss: int) -> str:
    """Build the Ken Burns filter chain for one shot.

    We upscale before zoompan and let zoompan output at final size. zoompan
    steps its crop window in whole input pixels, so on a small source the motion
    visibly stutters; giving it a supersampled source turns those steps into
    sub-pixel movement at output scale.
    """
    if kind == "auto":
        kind = AUTO_MOTIONS[idx % len(AUTO_MOTIONS)]
    if kind in ("none", "static"):
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"

    amt = float(cfg.get("zoom_amount", 0.14))
    nf = max(1, frames - 1)
    pre = (f"scale={w * ss}:{h * ss}:force_original_aspect_ratio=increase,"
           f"crop={w * ss}:{h * ss},setsar=1")
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"

    if kind == "zoom_in":
        z, x, y = f"1+{amt}*on/{nf}", cx, cy
    elif kind == "zoom_out":
        z, x, y = f"{1 + amt:.4f}-{amt}*on/{nf}", cx, cy
    elif kind == "pan_left":
        z, x, y = f"{1 + amt:.4f}", f"(iw-iw/zoom)*(1-on/{nf})", cy
    elif kind == "pan_right":
        z, x, y = f"{1 + amt:.4f}", f"(iw-iw/zoom)*on/{nf}", cy
    elif kind == "pan_up":
        z, x, y = f"{1 + amt:.4f}", cx, f"(ih-ih/zoom)*(1-on/{nf})"
    elif kind == "pan_down":
        z, x, y = f"{1 + amt:.4f}", cx, f"(ih-ih/zoom)*on/{nf}"
    else:
        raise BuildError(f"unknown motion '{kind}'")

    return (f"{pre},zoompan=z='{z}':x='{x}':y='{y}':d=1:s={w}x{h}:fps={cfg['fps']}")


def text_chain(text_cfg: dict, shot_idx: int, duration: float, w: int, h: int,
               font_file: str, work: Path) -> str:
    """Overlay a headline (and optional sub-line) that fades in and out.

    Written to a textfile rather than inlined because CJK copy is full of
    characters that would otherwise need escaping inside the filter string.
    """
    parts = []
    fade = float(text_cfg.get("fade", 0.4))
    start = float(text_cfg.get("start", 0.25))
    end = float(text_cfg.get("end") or max(start + 1.0, duration - 0.2))
    color = text_cfg.get("color", "#FFFFFF")
    position = text_cfg.get("position", "top")

    head_size = int(text_cfg.get("headline_size", round(h * 0.052)))
    sub_size = int(text_cfg.get("sub_size", round(head_size * 0.52)))
    base_y = {"top": h * 0.11, "center": (h - head_size) / 2, "bottom": h * 0.68}.get(position, h * 0.11)

    alpha = (f"if(lt(t,{start}),0,"
             f"if(lt(t,{start + fade}),(t-{start})/{fade},"
             f"if(lt(t,{end - fade}),1,max(0,({end}-t)/{fade}))))")

    text_dir = work / "text"
    text_dir.mkdir(parents=True, exist_ok=True)

    for key, size, y_off in (("headline", head_size, 0),
                             ("sub", sub_size, head_size * 1.45)):
        value = (text_cfg.get(key) or "").strip()
        if not value:
            continue
        tf = text_dir / f"{shot_idx:02d}_{key}.txt"
        tf.write_text(value.replace("\\n", "\n"), encoding="utf-8")
        parts.append(
            f"drawtext=fontfile='{esc(font_file)}':textfile='{esc(tf.as_posix())}'"
            f":fontsize={size}:fontcolor={color}"
            f":x=(w-text_w)/2:y={base_y + y_off:.0f}:line_spacing={size // 4}"
            f":borderw={max(2, size // 22)}:bordercolor=black@0.45"
            f":shadowcolor=black@0.5:shadowx=0:shadowy={max(2, size // 24)}"
            f":alpha='{alpha}'"
        )
    return ",".join(parts)


# ---------------------------------------------------------------- planning

def load_storyboard(path: Path) -> tuple[dict, Path]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    cfg = deep_merge(DEFAULTS, raw)
    root = path.parent.resolve()
    if not cfg.get("shots"):
        raise BuildError("storyboard has no 'shots'")
    return cfg, root


def resolve(root: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (root / p)


def plan_timeline(cfg: dict, shots: list[dict]) -> tuple[list[dict], float]:
    """Lay every shot on the master timeline.

    xfade overlaps neighbours, so each transition shortens the total by its own
    duration. Audio delays and subtitle times are derived from these starts --
    get this wrong and voice drifts out of sync with the picture.
    """
    d = cfg["defaults"]
    timeline, cursor, total = [], 0.0, 0.0
    for i, shot in enumerate(shots):
        trans_dur = float(shot.get("transition_duration", d["transition_duration"])) if i > 0 else 0.0
        lead_in = float(shot.get("lead_in", d["lead_in"]))
        tail = float(shot.get("tail", d["tail"]))

        if shot.get("_narration_duration"):
            duration = lead_in + shot["_narration_duration"] + tail
        else:
            duration = float(shot.get("duration") or 3.0)
        duration = max(duration, float(shot.get("min_duration", d["min_duration"])))
        # A transition cannot be longer than the shots it joins, or ffmpeg errors.
        if i > 0:
            trans_dur = min(trans_dur, duration * 0.5, timeline[-1]["duration"] * 0.5)

        start = 0.0 if i == 0 else cursor - trans_dur
        timeline.append({
            "index": i,
            "start": round(start, 3),
            "duration": round(duration, 3),
            "transition": shot.get("transition", d["transition"]) if i > 0 else None,
            "transition_duration": round(trans_dur, 3),
            "lead_in": lead_in,
        })
        cursor = start + duration
        total = cursor
    return timeline, round(total, 3)


# ---------------------------------------------------------------- stages

def prepare_audio(cfg: dict, root: Path, work: Path, shots: list[dict]) -> None:
    """Synthesize narration, caching by (text + voice settings)."""
    voice = cfg["voice"]
    audio_dir = work / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    for i, shot in enumerate(shots):
        if shot.get("audio"):  # caller supplied their own voice track
            src = resolve(root, shot["audio"])
            if not src.exists():
                raise BuildError(f"shot {i + 1}: audio not found: {src}")
            shot["_audio_path"] = src
            shot["_narration_duration"] = tts_mod.audio_duration(src)
            shot["_marks"] = {"words": [], "engine": "provided"}
            continue

        text = (shot.get("narration") or "").strip()
        if not text:
            continue

        v = deep_merge(voice, shot.get("voice", {}))
        key = digest(text, v["name"], v["rate"], v["volume"], v["pitch"])
        mp3, marks_path = audio_dir / f"{key}.mp3", audio_dir / f"{key}.json"

        if not (mp3.exists() and marks_path.exists()):
            print(f"  [tts] shot {i + 1}: {text[:24]}...")
            marks = tts_mod.synthesize(text, mp3, v["name"], v["rate"], v["volume"], v["pitch"])
            marks_path.write_text(json.dumps(marks, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            marks = json.loads(marks_path.read_text(encoding="utf-8"))

        shot["_audio_path"] = mp3
        shot["_marks"] = marks
        shot["_narration_duration"] = marks["duration"]


def prepare_frames(cfg: dict, root: Path, work: Path, shots: list[dict],
                   size: tuple[int, int]) -> None:
    """Optionally rebuild each product photo onto a branded canvas."""
    global_style = cfg.get("frame_style")
    frames_dir = work / "frames"

    for i, shot in enumerate(shots):
        if shot.get("video"):
            shot["_source"] = resolve(root, shot["video"])
            if not shot["_source"].exists():
                raise BuildError(f"shot {i + 1}: video not found: {shot['_source']}")
            continue

        if not shot.get("image"):
            raise BuildError(f"shot {i + 1}: needs 'image' or 'video'")
        src = resolve(root, shot["image"])
        if not src.exists():
            raise BuildError(f"shot {i + 1}: image not found: {src}")

        style = shot.get("frame", global_style)
        if style in (None, False):
            shot["_source"] = src
            continue

        if isinstance(style, str):
            style_path = resolve(root, style)
            style = json.loads(style_path.read_text(encoding="utf-8")) if style_path.exists() else style

        from compose_frame import compose  # imported here so ffmpeg-only runs skip Pillow
        key = digest(file_signature(src), json.dumps(style, sort_keys=True), size)
        out = frames_dir / f"{key}.jpg"
        if not out.exists():
            print(f"  [frame] shot {i + 1}: composing {src.name}")
            compose(src, out, size, style)
        shot["_source"] = out


def render_clips(cfg: dict, work: Path, shots: list[dict], timeline: list[dict],
                 size: tuple[int, int], font_file: str) -> list[Path]:
    """Render each shot to its own clip. Separate passes keep failures local
    and let the content-addressed cache skip unchanged shots."""
    w, h = size
    fps = cfg["fps"]
    ss = int(cfg["supersample"])
    clips_dir = work / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    for shot, tl in zip(shots, timeline):
        duration = tl["duration"]
        frames = max(2, round(duration * fps))
        motion = shot.get("motion", cfg["defaults"]["motion"])
        chain = motion_chain(motion, tl["index"], frames,
                             {**cfg["defaults"], "fps": fps}, w, h, ss)
        if shot.get("text"):
            overlay = text_chain(shot["text"], tl["index"], duration, w, h, font_file, work)
            if overlay:
                chain = f"{chain},{overlay}"
        chain = f"{chain},format=yuv420p"

        src = shot["_source"]
        key = digest(file_signature(src), chain, duration, fps, w, h, cfg["crf"], cfg["preset"])
        out = clips_dir / f"{key}.mp4"
        if not out.exists():
            print(f"  [clip] shot {tl['index'] + 1}/{len(shots)} "
                  f"({duration:.1f}s, {motion})")
            if shot.get("video"):
                cmd = ["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(src)]
            else:
                cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1",
                       "-framerate", str(fps), "-i", str(src)]
            cmd += ["-t", f"{duration:.3f}", "-vf", chain, "-an",
                    "-c:v", "libx264", "-preset", cfg["preset"], "-crf", str(cfg["crf"]),
                    "-pix_fmt", "yuv420p", "-r", str(fps), str(out)]
            run(cmd)
        paths.append(out)
    return paths


def build_cues(cfg: dict, shots: list[dict], timeline: list[dict]) -> list[dict]:
    """Shift each shot's word timings onto the master timeline and group them."""
    sub_cfg = cfg["subtitles"]
    cues: list[dict] = []
    for shot, tl in zip(shots, timeline):
        marks = shot.get("_marks")
        if not marks or not marks.get("words"):
            continue
        offset = tl["start"] + tl["lead_in"]
        words = [{"start": w["start"] + offset, "end": w["end"] + offset, "text": w["text"]}
                 for w in marks["words"]]
        cues += sub_mod.group_words(words, marks.get("text", shot.get("narration", "")),
                                    max_width=sub_cfg["max_width"])
    if sub_cfg.get("strip_punctuation", True):
        cues = sub_mod.strip_punctuation(cues)
    return cues


def assemble(cfg: dict, root: Path, work: Path, clips: list[Path], shots: list[dict],
             timeline: list[dict], total: float, size: tuple[int, int],
             ass_file: Path | None, font_family: str, font_file: str,
             out_path: Path) -> None:
    """One ffmpeg pass: crossfade the clips, mix the audio, burn the subtitles.

    Doing it in a single pass avoids re-encoding intermediate concatenations,
    which is where slideshow renders usually lose their sharpness.
    """
    w, h = size
    inputs: list[str] = []
    graph: list[str] = []

    for c in clips:
        # ffmpeg runs with cwd=work so the filter graph can reference sub.ass
        # without escaping an absolute path; inputs must be relative to it too.
        inputs += ["-i", c.relative_to(work).as_posix()]

    # ---- video: chain the crossfades
    if len(clips) == 1:
        vlabel = "0:v"
    else:
        vlabel = "0:v"
        for i in range(1, len(clips)):
            tl = timeline[i]
            trans = tl["transition"] or "fade"
            offset = max(0.0, tl["start"] + 0.0)
            out_label = f"vx{i}"
            graph.append(f"[{vlabel}][{i}:v]xfade=transition={trans}:"
                         f"duration={tl['transition_duration']:.3f}:offset={offset:.3f}[{out_label}]")
            vlabel = out_label

    if ass_file is not None:
        graph.append(f"[{vlabel}]subtitles=filename='{esc(ass_file.relative_to(work).as_posix())}':"
                     f"fontsdir='{esc(Path(font_file).parent.as_posix())}'[vout]")
        vlabel = "vout"

    # ---- audio: delay each narration onto the timeline, then mix
    idx = len(clips)
    voice_labels = []
    for shot, tl in zip(shots, timeline):
        if not shot.get("_audio_path"):
            continue
        inputs += ["-i", str(shot["_audio_path"])]
        delay_ms = int(round((tl["start"] + tl["lead_in"]) * 1000))
        label = f"n{idx}"
        gain = float(shot.get("voice_gain", 1.0))
        graph.append(f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
                     f"volume={gain},adelay={delay_ms}|{delay_ms}[{label}]")
        voice_labels.append(label)
        idx += 1

    if voice_labels:
        if len(voice_labels) == 1:
            graph.append(f"[{voice_labels[0]}]apad,atrim=0:{total:.3f},asetpts=N/SR/TB[voice]")
        else:
            graph.append("".join(f"[{l}]" for l in voice_labels) +
                         f"amix=inputs={len(voice_labels)}:normalize=0:dropout_transition=0,"
                         f"apad,atrim=0:{total:.3f},asetpts=N/SR/TB[voice]")
    else:
        inputs += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        graph.append(f"[{idx}:a]atrim=0:{total:.3f},asetpts=N/SR/TB[voice]")
        idx += 1

    bgm_cfg = cfg.get("bgm")
    alabel = "voice"
    if bgm_cfg:
        bgm_path = resolve(root, bgm_cfg["file"] if isinstance(bgm_cfg, dict) else bgm_cfg)
        if not bgm_path.exists():
            raise BuildError(f"bgm not found: {bgm_path}")
        vol = float(bgm_cfg.get("volume", 0.10)) if isinstance(bgm_cfg, dict) else 0.10
        fade = float(bgm_cfg.get("fade", 2.0)) if isinstance(bgm_cfg, dict) else 2.0
        duck = bgm_cfg.get("duck", True) if isinstance(bgm_cfg, dict) else True

        inputs += ["-stream_loop", "-1", "-i", str(bgm_path)]
        graph.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"atrim=0:{total:.3f},asetpts=N/SR/TB,volume={vol},"
            f"afade=t=in:st=0:d={min(1.5, total / 4):.2f},"
            f"afade=t=out:st={max(0.0, total - fade):.3f}:d={fade}[bgm]")
        idx += 1

        if duck and voice_labels and has_filter("sidechaincompress"):
            # Duck the music under the voice instead of picking one fixed level:
            # a level quiet enough for speech is inaudible in the gaps.
            graph.append("[voice]asplit=2[voice_main][voice_sc]")
            graph.append("[bgm][voice_sc]sidechaincompress=threshold=0.035:ratio=8:"
                         "attack=15:release=350:makeup=1[bgm_ducked]")
            graph.append("[voice_main][bgm_ducked]amix=inputs=2:normalize=0:"
                         "dropout_transition=0[amixed]")
        else:
            graph.append("[voice][bgm]amix=inputs=2:normalize=0:dropout_transition=0[amixed]")
        alabel = "amixed"

    loudness = cfg.get("loudness")
    if loudness:
        graph.append(f"[{alabel}]loudnorm=I={loudness}:TP=-1.5:LRA=11[aout]")
        alabel = "aout"

    filter_file = work / "filter.txt"
    filter_file.write_text(";\n".join(graph).strip(), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex_script", filter_file.name,
           "-map", f"[{vlabel}]", "-map", f"[{alabel}]",
           "-c:v", "libx264", "-preset", cfg["preset"], "-crf", str(cfg["crf"]),
           "-pix_fmt", "yuv420p", "-r", str(cfg["fps"]),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-t", f"{total:.3f}", str(out_path.resolve())]
    print(f"  [mux] assembling {total:.1f}s at {w}x{h}")
    run(cmd, cwd=work)


# ---------------------------------------------------------------- entrypoint

def build(storyboard_path: Path, preview: bool = False, dry_run: bool = False,
          out_override: str | None = None) -> Path:
    cfg, root = load_storyboard(storyboard_path)
    shots = cfg["shots"]

    size = tuple(cfg["resolution"]) if cfg.get("resolution") else ASPECTS[cfg["aspect"]]
    if preview:
        size = (size[0] // 2 // 2 * 2, size[1] // 2 // 2 * 2)
        cfg = deep_merge(cfg, {"preset": "ultrafast", "crf": 30, "supersample": 1,
                               "fps": min(cfg["fps"], 24)})
        cfg["subtitles"] = deep_merge(cfg["subtitles"], {"size": cfg["subtitles"]["size"] // 2,
                                                         "margin_v": cfg["subtitles"]["margin_v"] // 2})

    work = resolve(root, cfg.get("work_dir", "work"))
    work.mkdir(parents=True, exist_ok=True)
    out_path = resolve(root, out_override or cfg.get("output", "out/final.mp4"))
    if preview and not out_override:
        out_path = out_path.with_name(out_path.stem + "_preview" + out_path.suffix)

    font_file, font_family = resolve_font(cfg.get("font"), storyboard_has_cjk(shots))

    # A subtitle line that runs past the frame edge is the single most common way
    # a burnt-in caption gets ruined, and it depends on resolution, font size and
    # margins together -- so cap the configured width by what actually fits.
    sub = cfg["subtitles"]
    fits = (size[0] - 2 * sub.get("margin_h", 70)) / max(1, sub["size"])
    sub["max_width"] = round(min(float(sub["max_width"]), fits), 2)

    print(f"[1/5] narration ({len(shots)} shots)")
    prepare_audio(cfg, root, work, shots)

    timeline, total = plan_timeline(cfg, shots)
    engines = {s.get("_marks", {}).get("engine") for s in shots if s.get("_marks")}
    if "silent-fallback" in engines:
        print("  !! some narration is SILENT (TTS unreachable). "
              "Fix the network and re-run to get real voice-over.", file=sys.stderr)

    if dry_run:
        for shot, tl in zip(shots, timeline):
            print(f"  shot {tl['index'] + 1:>2}  {tl['start']:6.2f}s +{tl['duration']:5.2f}s  "
                  f"{tl['transition'] or '-':<10} {(shot.get('narration') or '')[:36]}")
        print(f"  total: {total:.2f}s -> {out_path}")
        return out_path

    print(f"[2/5] frames")
    prepare_frames(cfg, root, work, shots, size)

    print(f"[3/5] clips")
    clips = render_clips(cfg, work, shots, timeline, size, font_file)

    print(f"[4/5] subtitles")
    ass_file = None
    cues = build_cues(cfg, shots, timeline)
    if cues and cfg["subtitles"].get("enabled", True):
        style = {**cfg["subtitles"], "font": cfg["subtitles"].get("font_family", font_family)}
        ass_file = sub_mod.write_ass(cues, work / "sub.ass", size[0], size[1], style)
        sub_mod.write_srt(cues, out_path.with_suffix(".srt"))

    print(f"[5/5] assemble")
    assemble(cfg, root, work, clips, shots, timeline, total, size,
             ass_file, font_family, font_file, out_path)

    (work / "timeline.json").write_text(
        json.dumps({"total": total, "size": size, "fps": cfg["fps"], "shots": timeline},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✓ {out_path}  ({total:.1f}s, {size[0]}x{size[1]}, {len(cues)} subtitle cues)")
    return out_path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("storyboard")
    ap.add_argument("--preview", action="store_true",
                    help="half resolution, fastest encode -- for checking pacing")
    ap.add_argument("--dry-run", action="store_true", help="print the timeline and stop")
    ap.add_argument("--out", help="override the output path")
    args = ap.parse_args()

    if not shutil.which("ffmpeg"):
        print("ffmpeg is required. macOS: brew install ffmpeg | "
              "Ubuntu: sudo apt install ffmpeg | Windows: winget install Gyan.FFmpeg",
              file=sys.stderr)
        return 2
    try:
        build(Path(args.storyboard).resolve(), args.preview, args.dry_run, args.out)
    except BuildError as exc:
        print(f"\nBuild failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
