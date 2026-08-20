# create-video-skill

A Claude skill that turns product photos and a few facts into a finished
marketing video: script, TTS voice-over, word-accurate burnt-in subtitles, Ken
Burns motion, crossfades and ducked background music — rendered to MP4 in one
pass.

Everything runs locally through ffmpeg. No video-generation API, no API key,
nothing uploaded.

```
product photos + facts  →  script  →  storyboard.json  →  out/final.mp4 + final.srt
```

## Install

Copy the skill into your skills directory:

```bash
cp -r product-video ~/.claude/skills/
```

Then install its dependencies:

```bash
# macOS
brew install ffmpeg && pip install pillow edge-tts

# Ubuntu / Debian
sudo apt install ffmpeg fonts-noto-cjk && pip install pillow edge-tts

# Windows
winget install Gyan.FFmpeg && pip install pillow edge-tts
```

Verify:

```bash
python3 ~/.claude/skills/product-video/scripts/check_env.py --tts
```

## Try it

```bash
cd examples/smoke-test
python3 make_placeholders.py
python3 ../../product-video/scripts/build_video.py storyboard.json
```

Generates three synthetic placeholder photos, then renders a 15-second
1080×1920 video from them — enough to confirm the install works end to end.

## Use it

Ask Claude for a video and hand over the photos:

> 这是我们新款降噪耳机的产品图，帮我做一个 30 秒的抖音视频，主打 42 分贝降噪和 12 小时续航，现在下单立减 100。

Claude writes the script, builds the storyboard, and renders it. Editing the
copy and re-rendering takes seconds — TTS clips, composed frames and shot clips
are all cached by content.

## What's in it

| Path | |
|---|---|
| `product-video/SKILL.md` | The skill itself |
| `product-video/scripts/build_video.py` | Storyboard → MP4 |
| `product-video/scripts/tts.py` | Voice-over with word-level timings (edge-tts) |
| `product-video/scripts/subtitles.py` | Word timings → readable cues → ASS/SRT |
| `product-video/scripts/compose_frame.py` | Product photo → styled full-bleed frame |
| `product-video/scripts/check_env.py` | Preflight check with per-OS fix instructions |
| `product-video/assets/styles/` | Frame presets |
| `product-video/references/` | Storyboard schema, script writing, troubleshooting |
| `examples/smoke-test/` | Runnable end-to-end check |

## Notes

- **Voice.** `edge-tts` is free and needs no key, and its Mandarin voices are
  good. If it cannot reach the network the render still completes with a silent
  track (and says so) so pacing stays reviewable; you can supply your own
  recorded audio per shot instead.
- **Fonts.** Burnt-in Chinese subtitles need a font with CJK glyph coverage.
  `check_env.py` verifies real coverage rather than trusting fontconfig, which
  will happily return a Latin-only face.
- **Music.** Bring a track you have the rights to. It is side-chained to duck
  under the voice.
