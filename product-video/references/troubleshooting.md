# Setup, platform specs, and fixing what breaks

- [Install](#install)
- [Platform specs](#platform-specs)
- [Sourcing images](#sourcing-images)
- [When something breaks](#when-something-breaks)
- [Debugging a render](#debugging-a-render)
- [Speed](#speed)

## Install

Run `python3 scripts/check_env.py --tts` first — it reports exactly what is
missing and the command to fix it.

```bash
# macOS
brew install ffmpeg
pip install pillow edge-tts

# Ubuntu / Debian
sudo apt install ffmpeg fonts-noto-cjk
pip install pillow edge-tts

# Windows
winget install Gyan.FFmpeg
pip install pillow edge-tts
```

`ffmpeg` does the rendering, `pillow` composes the frames, `edge-tts` provides
the voice. Only ffmpeg is strictly required: without pillow you lose frame
styling, and without a reachable edge-tts the video renders with a silent track
so you can still review pacing.

## Platform specs

| Platform | Aspect | Resolution | Max length | Notes |
|---|---|---|---|---|
| 抖音 / TikTok | 9:16 | 1080×1920 | 10 min (15–35s performs) | Bottom ~15% and right ~12% are covered by UI |
| 小红书 | 9:16 / 3:4 | 1080×1920 / 1080×1440 | 5 min | 3:4 fills more of the feed card |
| 视频号 | 9:16 | 1080×1920 | 30 min | Larger subtitles; older audience |
| B 站竖屏 | 9:16 | 1080×1920 | — | Horizontal 16:9 for the main feed |
| YouTube Shorts | 9:16 | 1080×1920 | 60s | Hard 60s cut-off |
| Instagram Reels | 9:16 | 1080×1920 | 90s | Keep top 10% clear |
| 淘宝 / 京东 主图视频 | 1:1 or 16:9 | 1080×1080 | 60s (9s for 主图) | Autoplays muted — must work silently |
| Landing page / email | 16:9 | 1920×1080 | — | |

Safe-area rule for 9:16: keep anything that must be read inside the middle 70%
vertically. `margin_v: 280` in `subtitles` clears TikTok/Douyin chrome; titles
belong at `position: "top"`.

## Sourcing images

**Product photos.** Best case is a clean shot per selling point: hero, detail,
in-use, scale reference, packaging, CTA. Any resolution works as long as the
short edge is at least the video's short edge (1080 for 9:16) — the Ken Burns
move crops in, so anything smaller goes soft. `trim_white` handles the flat
studio border that marketplace photos carry.

**Scene images you do not have.** Two ways to fill the gaps:

1. Generate them. Prompt for the *situation*, not the product: `地铁车厢内景，
   早高峰，冷色调，浅景深，无人物正脸，摄影感` — then composite the real product
   on top with `scene.json` so the product stays truthful. Never let a generated
   image stand in for the product itself; the photo of what you actually ship is
   the one thing that cannot be synthetic.
2. Build them from what you have. `blur-soft.json` derives a background from the
   product photo itself, which gives a full-bleed frame from a single square
   listing image and keeps the whole video colour-consistent.

**Screenshots and graphics.** Set `"frame": false` and `"motion": "none"` on
those shots — restyling a screenshot fights its own layout, and moving it makes
the type unreadable.

## When something breaks

**Subtitles render as boxes (□□□).** The font has no Chinese glyphs. Install
`fonts-noto-cjk`, or set `"font": "/path/to/font.ttc"` in the storyboard.
`check_env.py` reports which face was picked — it verifies real glyph coverage
rather than trusting fontconfig, which will happily return a Latin-only font.

**Narration is silent and the log says `edge-tts unavailable`.** The renderer
fell back to a silent track so you could still check pacing. Causes: no network,
a proxy intercepting TLS, or a corporate firewall blocking
`speech.platform.bing.com`. Verify with `python3 scripts/check_env.py --tts`.
If it cannot be reached, record the voice yourself and point each shot at it
with `"audio": "vo/shot01.mp3"` — the rest of the pipeline is unchanged, and
timings are read from your files.

**Voice drifts out of sync with the picture.** Delete `work/` and re-render.
This happens when narration text was edited while a stale clip cache survived —
`--dry-run` will show whether the planned timeline matches what you expect.

**`xfade` fails or a transition looks wrong.** Transitions are clamped to half
the shorter neighbouring shot, so the usual cause is a transition name ffmpeg
does not have. Check the spelling against
`ffmpeg -h filter=xfade`.

**Render fails with a filter error.** The full graph is written to
`work/filter.txt` and the failing command is printed. Run it by hand from inside
`work/` to see ffmpeg's own message.

**The video is way over the platform's size limit.** Raise `crf` (23–26 is still
clean for talking-head-style product video) or drop `fps` to 24. Encoding at
`preset: "slow"` gives a smaller file for the same quality if you can wait.

**Colours look washed out after upload.** Platforms re-encode. Avoid very dark
gradients with fine detail — banding survives one encode but not two. A slightly
brighter, higher-contrast grade holds up better.

**Music drowns the voice.** Lower `bgm.volume` to 0.06–0.08 and confirm `duck`
is on. If `check_env.py` warned that `sidechaincompress` is missing, the build
of ffmpeg is minimal — install a full one.

## Debugging a render

The work directory is the record of what happened:

```
work/
  timeline.json   every shot's start, length and transition
  filter.txt      the exact filter graph of the final pass
  sub.ass         the burnt-in subtitles, editable by hand
  audio/          TTS clips + word timings, keyed by text+voice
  frames/         composed frames, keyed by photo+style+size
  clips/          rendered shot clips, keyed by everything above
```

Useful moves:

- `--dry-run` prints the timeline in a second. Check pacing here, not after an
  encode.
- `--preview` renders at half resolution with the fastest encoder — seconds
  instead of minutes, enough to judge motion, cuts and subtitle placement.
- Edit `work/sub.ass` and re-run to fix one awkward caption without touching
  the narration; the clip cache means only the final pass re-runs.
- Delete one file under `work/clips/` to force just that shot to re-render.

## Speed

Renders are dominated by `zoompan` on supersampled frames. If a render is too
slow: set `"supersample": 1` (motion gets slightly steppier), use
`"motion": "none"` on shots that do not need movement, or work in `--preview`
until the edit is locked and render at full quality once.

A typical 30-second, 8-shot 1080×1920 render takes roughly one to two minutes on
a laptop. Re-renders after a copy edit take seconds, because everything is
cached by content.
