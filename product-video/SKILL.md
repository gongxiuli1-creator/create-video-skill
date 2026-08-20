---
name: product-video
description: >-
  Turn product photos plus a few facts into a finished marketing video — script,
  TTS voice-over, word-accurate burnt-in subtitles, Ken Burns motion, transitions
  and ducked background music — rendered to MP4 in one pass. Use this whenever
  someone wants to make or edit a video out of images: 产品视频、带货视频、短视频、
  宣传片、口播视频、主图视频, promo video, product demo, explainer, slideshow video,
  or a clip for 抖音 / 小红书 / 视频号 / TikTok / Reels / Shorts. Also use it to add
  voice-over or burnt-in subtitles to existing footage, to re-cut a video for a
  different platform's aspect ratio, or to storyboard before rendering. Reach for
  it even when the word "video" never appears — "把这些产品图做成能发抖音的东西",
  "给这几张图配个口播", "做个 30 秒的介绍" all belong here.
---

# Product video

Turn a folder of product photos and a handful of facts into a finished,
narrated, subtitled MP4.

```
product photos + facts
   └─ script            you write the copy, one line per shot
      └─ storyboard.json   one file describing the whole video
         └─ build_video.py
            ├─ TTS voice-over + word-level timings   (edge-tts, free, no key)
            ├─ product photos rebuilt on a styled canvas
            ├─ Ken Burns motion + crossfades
            ├─ subtitles cut on the spoken words, burnt in
            └─ music ducked under the voice
               └─ out/final.mp4  +  out/final.srt
```

Everything is local and deterministic. No video-generation API, no key, no
upload. Re-rendering after a copy edit takes seconds because TTS clips, composed
frames and shot clips are cached by content.

## Start here

```bash
python3 scripts/check_env.py --tts
```

It reports ffmpeg, Pillow, edge-tts, whether a font with real Chinese glyph
coverage is installed, and whether TTS can reach the network — with the exact
install command for anything missing. Run it before the first render in a new
environment; a missing CJK font otherwise shows up as boxes only after a full
encode.

## What to find out first

You can draft from very little, so gather what you can and start — do not
interrogate the user. The things that actually change the output:

- **The photos.** Which product, how many shots, what each one shows.
- **The platform and length.** Decides aspect ratio, subtitle margins and how
  many shots fit. Default to 9:16 / 30 seconds if unstated.
- **Two or three checkable facts.** A number, a spec, a result. Copy without
  them is filler, and Chinese advertising law effectively bans the superlatives
  people reach for instead — see `references/copywriting.md`.
- **The offer.** What the viewer should do and what they get. Without it the
  video ends on a shrug.

If some are missing, write the draft with a clearly marked placeholder rather
than stopping. A concrete draft gets a useful correction; a list of questions
gets a delay.

## Workflow

**1. Write the script before anything else.** One line of narration per shot,
each under 20 characters, opening on a hook that names the viewer's situation.
Read `references/copywriting.md` — it covers structures, the first three
seconds, writing for a synthetic voice (spell `42dB` as 四十二分贝 in the
narration, keep `42dB` in the on-screen title), and the superlatives that get
uploads rejected in China. Show the script to the user and settle it here. Copy
is free to change now and expensive to change after an encode.

**2. Set up a project folder.**

```
<project>/
  storyboard.json
  imgs/          product photos
  scenes/        generated or stock backgrounds (optional)
  work/          cache — safe to delete, do not commit
  out/           final.mp4 + final.srt
```

**3. Fill the gaps in the imagery.** If a shot has no photo, generate the
*scene* — `地铁车厢内景，早高峰，冷色调，浅景深，摄影感` — and composite the real
product over it using the `scene.json` style. Never let a generated image stand
in for the product itself: the photo of what actually ships is the one thing
that cannot be synthetic. `blur-soft.json` can also build a full-bleed frame out
of a single square listing photo, which is often enough.

**4. Write the storyboard.** Full schema in `references/storyboard.md`. The
short version:

```json
{
  "output": "out/final.mp4",
  "aspect": "9:16",
  "voice": { "name": "zh-CN-XiaoxiaoNeural", "rate": "+8%" },
  "frame_style": "../product-video/assets/styles/tech-blue.json",
  "bgm": { "file": "assets/bgm.mp3", "volume": 0.10, "duck": true },
  "subtitles": { "margin_v": 280 },
  "shots": [
    { "image": "imgs/01.jpg", "narration": "每天通勤两小时，耳朵一直在受罪。",
      "text": { "headline": "通勤两小时" }, "motion": "zoom_in" },
    { "image": "imgs/02.jpg", "narration": "所以我们把降噪做到了四十二分贝。",
      "text": { "headline": "42dB 主动降噪" }, "transition": "slideleft" }
  ]
}
```

Set only what the defaults get wrong. `motion: "auto"` alternates zoom and pan
across shots, which is what keeps still images from reading as a slideshow —
override it per shot when the content demands it, not to be varied.

**5. Check the timeline, then preview, then render.**

```bash
python3 scripts/build_video.py storyboard.json --dry-run   # timeline, ~1s
python3 scripts/build_video.py storyboard.json --preview   # half-res proof
python3 scripts/build_video.py storyboard.json             # final
```

`--dry-run` prints each shot's start and length. Pacing problems are copy
problems: fix them in the script, where they are free. `--preview` renders in
seconds and is enough to judge motion, cuts and subtitle placement.

**6. Deliver and say what you would change.** Hand over the MP4 and the `.srt`,
state the runtime and dimensions, and flag anything you had to guess or
placeholder. If the voice track came out silent, say so plainly — that means TTS
was unreachable, not that the render succeeded quietly.

## Judgment that separates a good render from a bad one

**Let the narration set the pace.** Shot lengths come from the voice-over plus a
`lead_in` and `tail`. Do not hand-set `duration` on a shot that has narration —
you will either clip the last word or leave dead air.

**One idea per shot.** A line containing 而且 or 同时 is two shots. The viewer
reads the subtitle, looks at the image, and moves on; giving them two things to
hold does not double the information, it halves it.

**Titles at the top, subtitles at the bottom, never both at the bottom.** On
9:16, raise `subtitles.margin_v` to ~280 so platform UI does not cover the
captions.

**Assume the sound is off.** Most feed playback is muted, and marketplace main
videos always are. Read the on-screen `text` values in order with the narration
removed: if they no longer make the case, the titles are decoration rather than
argument.

**Vary transitions only where the cut means something.** `fade` everywhere,
with one `slideleft` into the new feature and a `fadewhite` into the CTA, looks
directed. A different wipe on every cut looks like a template.

**Music under, not over.** Start at `volume: 0.10` with `duck: true`, which
side-chains the music to the voice so it drops while someone is speaking and
returns in the gaps. Use a track the user has rights to — a copyright claim
takes down the whole upload.

## Bundled files

| Path | What it is |
|---|---|
| `scripts/check_env.py` | Preflight: ffmpeg, filters, fonts, TTS reachability |
| `scripts/build_video.py` | Storyboard → MP4. The main entry point |
| `scripts/tts.py` | Voice-over + word timings; `--list-voices zh-CN` |
| `scripts/subtitles.py` | Word timings → readable cues → ASS/SRT |
| `scripts/compose_frame.py` | Product photo → styled full-bleed frame |
| `assets/styles/*.json` | Frame presets: blur-soft, tech-blue, clean-light, luxe-dark, scene |
| `assets/storyboard.template.json` | Commented starting point |
| `references/storyboard.md` | Every storyboard field, motion, transitions, voices |
| `references/copywriting.md` | Script structures, hooks, TTS-safe phrasing, ad-law traps |
| `references/troubleshooting.md` | Install, platform specs, failure modes, speed |

## Language

The pipeline is language-agnostic: subtitles are cut from whatever the TTS
engine speaks, so choosing the language is just choosing the voice.

- **Chinese**: `"voice": {"name": "zh-CN-XiaoxiaoNeural"}` — needs a font with
  CJK glyphs (auto-detected and verified; `check_env.py` reports what's there).
- **English**: `"voice": {"name": "en-US-JennyNeural"}` (or `en-US-GuyNeural`) —
  works with any sans font, no CJK font required. Word spacing and word-boundary
  line wrapping are handled automatically.
- **Mixed copy** (中文 narration with English product names) is fine — width is
  measured per glyph, and latin runs inside CJK text keep their spacing.
- One video, one language of subtitles. For a bilingual release, render twice
  from two storyboards that share the same `shots` images — the cache makes the
  second render cheap.

## Working without TTS

If `edge-tts` cannot reach the network, the render still completes with a silent
track so pacing and layout stay reviewable — the log says so, loudly. To ship a
real voice-over from that state, record it (or use another engine) and point each
shot at your own file:

```json
{ "image": "imgs/01.jpg", "audio": "vo/01.mp3",
  "narration": "每天通勤两小时，耳朵一直在受罪。" }
```

Shot length is read from the audio file. Keep `narration` — it is still used to
break the subtitles sensibly.

## Beyond product videos

The same pipeline handles anything that is images plus narration: course
lessons, changelog and release videos, conference recaps, real-estate listings,
recipe walkthroughs. Swap the frame style, keep the workflow.
