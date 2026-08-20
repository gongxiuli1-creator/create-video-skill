# Storyboard schema

The storyboard is a single JSON file that fully describes the video. `build_video.py`
reads it and produces the MP4 plus a matching `.srt`. Every path inside it is
resolved relative to the JSON file's own directory, so a project folder is
self-contained and portable.

- [Minimal example](#minimal-example)
- [Top-level fields](#top-level-fields)
- [Shot fields](#shot-fields)
- [Frame styles](#frame-styles)
- [Motion](#motion)
- [Transitions](#transitions)
- [Subtitles](#subtitles)
- [Music](#music)
- [Timing model](#timing-model)
- [Voices](#voices)
- [Caching](#caching)

## Minimal example

```json
{
  "output": "out/final.mp4",
  "aspect": "9:16",
  "frame_style": "../assets/styles/tech-blue.json",
  "shots": [
    { "image": "imgs/hero.jpg",   "narration": "每天通勤两小时，耳朵却一直在受罪。" },
    { "image": "imgs/detail.jpg", "narration": "42 分贝主动降噪，把地铁的轰鸣关在门外。" },
    { "image": "imgs/cta.jpg",    "narration": "今天下单立减一百元。" }
  ]
}
```

Everything else has a default. Add fields only when the default is wrong — a
storyboard that overrides nothing is easier to revise than one that pins
every knob.

## Top-level fields

| Field | Default | Notes |
|---|---|---|
| `output` | `out/final.mp4` | Final MP4. The `.srt` is written beside it. |
| `aspect` | `"9:16"` | `9:16` `16:9` `1:1` `4:5` `3:4`. See [platform sizes](troubleshooting.md#platform-specs). |
| `resolution` | from `aspect` | `[1080, 1920]` to override exactly. |
| `fps` | `30` | 30 is right for nearly everything; 60 only for fast motion. |
| `voice` | `{"name": "zh-CN-XiaoxiaoNeural", "rate": "+0%"}` | Applies to every shot; see [Voices](#voices). |
| `frame_style` | `null` | Style object or path to a style JSON. `null` uses the raw photo. |
| `defaults` | see below | Per-shot values inherit from here. |
| `subtitles` | enabled | See [Subtitles](#subtitles). |
| `bgm` | `null` | See [Music](#music). |
| `font` | auto | A font file path or family name. Auto-detection picks a CJK face. |
| `loudness` | `-16` | LUFS target. `-16` suits phone playback and most social platforms. |
| `crf` / `preset` | `20` / `medium` | x264 quality. Lower CRF = larger, sharper file. |
| `supersample` | `2` | Upscale factor before Ken Burns. Drop to `1` if renders are slow. |
| `work_dir` | `work` | Cache directory; safe to delete. |

`defaults` holds the per-shot fallbacks:

```json
"defaults": {
  "transition": "fade",
  "transition_duration": 0.5,
  "motion": "auto",
  "zoom_amount": 0.14,
  "lead_in": 0.25,
  "tail": 0.45,
  "min_duration": 2.0
}
```

`lead_in` is silence before the narration starts, `tail` is the breath after it
ends. They are what stops a video from feeling like sentences jammed together.

## Shot fields

| Field | Notes |
|---|---|
| `image` | Product photo or rendered scene. Required unless `video` is given. |
| `video` | Use a video clip instead of a still. It is scaled/cropped to fill and looped to length; motion is ignored. |
| `narration` | What the voice says. Drives the shot's length and its subtitles. |
| `audio` | Use your own recorded voice file instead of TTS. Length is read from the file. |
| `duration` | Length in seconds for a shot with no narration (default 3.0). |
| `min_duration` | Floor for a shot's length — useful when the copy is short but the image needs time. |
| `motion` | See [Motion](#motion). |
| `transition` / `transition_duration` | How this shot enters. Ignored on the first shot. |
| `text` | On-screen title, see below. |
| `frame` | Per-shot style override, or `false` to use the raw photo. |
| `voice` | Per-shot voice override — a second speaker, or a slower line for emphasis. |
| `voice_gain` | Linear gain on this shot's narration (e.g. `1.2`). |
| `lead_in` / `tail` | Per-shot pacing override. |

`text` renders a title that fades in and out over the shot:

```json
"text": {
  "headline": "42dB 主动降噪",
  "sub": "地铁里也能听清每一个字",
  "position": "top",
  "headline_size": 92,
  "sub_size": 46,
  "color": "#FFFFFF",
  "start": 0.25,
  "fade": 0.4
}
```

`position` is `top` (default), `center`, or `bottom`. Keep titles at `top` in
9:16 — the bottom belongs to the subtitles, and stacking them there means the
viewer reads neither. Use `\n` inside `headline` to force a line break.

## Frame styles

A style rebuilds each photo on a full-bleed canvas so shots of different sizes
and backgrounds cut together as one piece. Set it globally with `frame_style`,
override per shot with `frame`, or set `"frame": false` to leave a photo alone
(right for a screenshot or an already-designed graphic).

Presets live in `assets/styles/`:

| Preset | For |
|---|---|
| `blur-soft.json` | Default. Background derived from the photo itself. Works with any product. |
| `tech-blue.json` | Electronics, apps, tools. |
| `clean-light.json` | Beauty, food, apparel. Use a dark subtitle colour or heavier outline. |
| `luxe-dark.json` | Jewellery, watches, spirits. |
| `scene.json` | Composite the product over a lifestyle scene image. |

Structure of a style:

```json
{
  "background": { "type": "blur|solid|gradient|image", "blur": 64, "darken": 0.38,
                  "color": "#111111", "colors": ["#0B1220", "#16457F"], "angle": 145,
                  "file": "scenes/kitchen.jpg", "saturation": 1.1 },
  "product":    { "scale": 0.80, "anchor": "center|top|bottom", "offset_y": -0.02,
                  "radius": 36, "trim_white": true,
                  "shadow": { "blur": 56, "opacity": 0.45, "dy": 26 } },
  "vignette": 0.22
}
```

`trim_white` crops the flat studio border that listing photos carry. It is on by
default and skips itself when the photo has no such border.

## Motion

| Value | Effect |
|---|---|
| `auto` | Cycles zoom in → pan right → zoom out → pan left across shots. |
| `zoom_in` / `zoom_out` | Slow push in or pull out. |
| `pan_left` / `pan_right` / `pan_up` / `pan_down` | Drift across the frame. |
| `none` | Static. |

`auto` is the right default: alternating direction is what keeps a still-image
video from feeling like a slideshow, and doing it by hand across ten shots is
tedious and easy to get wrong. Reach for an explicit value when the content
demands it — `zoom_in` on a hero shot, `none` on a text-heavy screenshot where
movement would make the type unreadable.

`zoom_amount` (default `0.14`) controls how far the move travels. Above ~0.25 it
reads as a zoom effect rather than as life in the frame.

## Transitions

Any [ffmpeg xfade transition](https://ffmpeg.org/ffmpeg-filters.html#xfade)
works. The ones worth using: `fade`, `fadeblack`, `fadewhite`, `dissolve`,
`wipeleft`, `wiperight`, `slideleft`, `slideright`, `slideup`, `circleopen`,
`smoothleft`, `pixelize`.

Default to `fade` and vary only where the cut means something — a `slideleft`
into a new feature, `fadewhite` into a final CTA. A video where every cut is a
different wipe looks like a template, not a product.

Transitions are auto-clamped to half the shorter neighbouring shot, so a long
transition on a short shot cannot break the render.

## Subtitles

```json
"subtitles": {
  "enabled": true,
  "size": 60,
  "color": "#FFFFFF",
  "outline_color": "#000000",
  "outline": 3.5,
  "bold": 1,
  "margin_v": 210,
  "margin_h": 70,
  "max_width": 16,
  "strip_punctuation": true,
  "font_family": "Noto Sans CJK SC",
  "border_style": 1
}
```

`max_width` is measured in CJK columns — one Chinese glyph is 1.0, one Latin
character 0.5 — and is automatically capped to what actually fits the frame, so
a caption can never run past the edge.

`margin_v` is the distance from the bottom. Raise it to ~280 on 9:16 to clear
the caption and UI chrome that TikTok/Douyin/Reels overlay on the lower part of
the screen. `border_style: 3` swaps the outline for an opaque box, which is
worth it over a busy photo.

`strip_punctuation` drops trailing marks. Short-form Chinese subtitles read
cleaner without them; turn it off for formal or instructional content.

Timing comes from the TTS engine's word boundaries, so cues land on the spoken
words. Lines break at punctuation first and at the width limit only as a
fallback, so a clause is not split down the middle.

## Music

```json
"bgm": { "file": "assets/bgm.mp3", "volume": 0.10, "duck": true, "fade": 2.0 }
```

The track loops to fill the video and fades out at the end. With `duck` on, the
music is side-chained to the voice: it drops while someone is speaking and comes
back up in the gaps. That is better than picking one fixed level, because a
level quiet enough to sit under speech is inaudible on its own.

Start at `volume: 0.10` and only raise it if the video is mostly wordless. Use
music you have the rights to — a copyright claim on the soundtrack takes down
the whole upload.

## Timing model

Each shot's length is `lead_in + narration + tail`, floored at `min_duration`.
Crossfades overlap neighbours, so the total is the sum of shot lengths minus
every transition duration.

`--dry-run` prints the resulting timeline without rendering:

```
shot  1    0.00s + 4.47s  -          每天通勤两小时，耳朵却一直在受罪
shot  2    3.87s + 6.84s  slideleft  42 分贝主动降噪，把地铁的轰鸣关在门外
total: 15.23s
```

Check this before rendering. Pacing problems are copy problems, and they are
free to fix here and expensive to fix after an encode.

## Voices

```json
"voice": { "name": "zh-CN-XiaoxiaoNeural", "rate": "+8%", "volume": "+0%", "pitch": "+0Hz" }
```

`python3 scripts/tts.py --list-voices zh-CN` lists everything available.

| Voice | Character |
|---|---|
| `zh-CN-XiaoxiaoNeural` | Warm female. The safe default for consumer products. |
| `zh-CN-YunxiNeural` | Younger male. Suits tech and gaming. |
| `zh-CN-YunjianNeural` | Firm male, presenter energy. Sports, tools, hardware. |
| `zh-CN-XiaoyiNeural` | Bright, lively female. Beauty, lifestyle. |
| `zh-CN-YunyangNeural` | Newsreader male. Formal, B2B. |
| `zh-HK-HiuMaanNeural` / `zh-TW-HsiaoChenNeural` | Cantonese / Taiwanese Mandarin. |
| `en-US-JennyNeural` / `en-US-GuyNeural` | English. |

`rate: "+8%"` to `"+12%"` suits short-form video — the default pace sounds slow
next to what viewers are used to on TikTok and Douyin.

The subtitle language simply follows the narration language — pick an `en-US`
voice and write English narration to get English subtitles. English-only
storyboards do not need a CJK font; Chinese ones do (the build checks the
storyboard and only demands CJK glyph coverage when Chinese text is present).

## Caching

TTS clips, composed frames and rendered shot clips are all content-addressed in
`work/`. Change one line of narration and only that shot is redone. Delete
`work/` to force a clean rebuild.
