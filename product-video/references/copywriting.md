# Writing the script

The rendering is the easy half. What decides whether a product video works is
the first three seconds and whether each line earns the next one. Write the
script before touching the storyboard.

- [Length and shot count](#length-and-shot-count)
- [Structures that work](#structures-that-work)
- [The first three seconds](#the-first-three-seconds)
- [Writing lines a TTS voice can read](#writing-lines-a-tts-voice-can-read)
- [The call to action](#the-call-to-action)
- [Platform notes](#platform-notes)
- [Advertising-law traps (China)](#advertising-law-traps-china)
- [Worked example](#worked-example)

## Length and shot count

One line of narration per shot. A shot that has to carry two sentences is a shot
the viewer has already stopped looking at.

| Target | Shots | Narration | Use for |
|---|---|---|---|
| 15s | 4–5 | ~55 Chinese characters | Feed ads, one single selling point |
| 30s | 7–9 | ~110 characters | The default for a product launch |
| 60s | 12–16 | ~220 characters | Explaining something genuinely new |

Mandarin TTS at `rate: "+8%"` runs roughly 4.5–5 characters per second, so
character count is a reliable proxy for runtime. Confirm with `--dry-run`
before rendering.

## Structures that work

**Problem → product → proof → offer.** The default. Nothing beats it for a
product whose value is obvious once explained.

```
1  痛点：观众已经在经历的具体场景
2  转折：所以我们做了这个
3  卖点一：一个可验证的数字或事实
4  卖点二：第二个，不要超过三个
5  证据：销量、复购、实测、资质
6  行动：现在做什么，能得到什么
```

**Before / after.** Strongest when the product's effect is visual. Two shots of
the same scene, the copy naming only the difference.

**Unboxing / first use.** Suits products whose appeal is tactile. Follow the
real order of use — the viewer is mentally doing it with you.

**List.** "买之前一定要知道的三件事." Reliable but forgettable; the numbering
carries attention, so keep it to three or five.

**Scene-led.** Open on the situation, not the product. Best for something whose
category the viewer does not already shop for.

Pick one and commit. A 30-second video that switches structure halfway reads as
two half-videos.

## The first three seconds

Most viewers leave here, so the first line has one job: make staying feel
cheaper than swiping. Four openings that reliably do it:

| Type | Example |
|---|---|
| Name their moment | 每天通勤两小时，耳朵一直在受罪。 |
| Concrete number | 一杯咖啡的钱，换十二小时安静。 |
| Break an assumption | 降噪耳机戴久了头疼？问题不在降噪。 |
| Result first | 地铁里，我把音量调到了 30%。 |

What does not work: the brand name, a greeting, "今天给大家介绍一款…". Those
spend the only three seconds you are guaranteed on information the viewer
did not ask for.

Pair the opening line with your strongest image. A weak photo on shot 1 undoes
a good hook.

## Writing lines a TTS voice can read

A synthetic voice reads exactly what is written, so the script has to be written
for the ear.

- **Spell numbers and units the way they are said.** `42dB` → `四十二分贝`;
  `¥199` → `一百九十九元`; `10000mAh` → `一万毫安`. Keep the digits in the
  on-screen `text` — the eye reads `42dB` faster than 四十二分贝, and the ear
  the other way round.
- **Read acronyms out or drop them.** `IPX7` becomes `防水等级 IPX7` only if the
  audience knows it; otherwise say 洗澡也能戴.
- **Short sentences.** Under 20 characters each. Commas are where the subtitle
  breaks and where the voice breathes, so put them where you want both.
- **Write spoken Chinese, not written Chinese.** 具备 → 有; 该产品 → 它;
  进行充电 → 充电. Read the line out loud; if you would not say it, rewrite it.
- **One idea per line.** If a line has a 而且 or a 同时 in it, it is two shots.
- **Give a hard consonant to the emphasis.** TTS engines flatten stress, so the
  word order has to do the work: put the number or the verdict at the end of the
  clause, where the pitch naturally falls.

## The call to action

Be specific about the action and about what happens next. 点击下方链接 is an
instruction; 现在下单立减一百，前一百名送替换耳塞 is a reason. Keep it on the
last shot with the product visible and the offer also on screen as `text` —
audio-off viewing is the norm, and an offer nobody can see does not convert.

## Platform notes

| Platform | Aspect | Length | Watch out for |
|---|---|---|---|
| 抖音 / TikTok | 9:16 | 15–35s | UI covers the bottom ~15%: raise `margin_v` to ~280 |
| 小红书 | 9:16 or 3:4 | 20–60s | Softer, more personal tone; heavy sell underperforms |
| 视频号 | 9:16 | 20–60s | Older audience; larger subtitles, slower `rate` |
| YouTube Shorts | 9:16 | <60s | Subtitles matter more; many viewers are non-native |
| Instagram Reels | 9:16 or 4:5 | 15–30s | Keep the top 10% clear of text |
| 淘宝 / 京东 detail page | 1:1 or 16:9 | 15–30s | Often plays muted and looping — the video must work with no sound at all |

When a video will play muted, the on-screen `text` has to carry the whole
argument on its own. Write those titles as a standalone sequence and check that
they still make the case when read in order with the narration removed.

## Advertising-law traps (China)

China's 广告法 prohibits superlatives and unprovable claims in advertising, and
platforms reject uploads over them. Avoid, in narration *and* in on-screen text:

- 最 anything (最好、最便宜、最强), 第一, 顶级, 极致, 唯一, 首选, 国家级, 世界级
- 100%, 永久, 绝对, 彻底根治, 无副作用
- Medical-effect claims for a non-medical product (治疗, 疗效, 抗癌)
- Unsubstantiated comparisons naming a competitor

Rewrite as something checkable: 最好的降噪 → 实测降噪 42 分贝; 销量第一 →
上月售出 12,000 件. A specific number is both legal and more persuasive than a
superlative — so this constraint usually improves the script.

## Worked example

30 seconds, 8 shots, noise-cancelling headphones.

| # | Narration | On-screen | Image |
|---|---|---|---|
| 1 | 每天通勤两小时，耳朵一直在受罪。 | 通勤两小时 | 地铁场景 |
| 2 | 地铁的轰鸣，其实有九十分贝。 | 90dB | 数据图 / 场景 |
| 3 | 所以我们把降噪做到了四十二分贝。 | 42dB 主动降噪 | 产品正面 |
| 4 | 戴上之后，报站声还在，轰鸣没了。 | 只留下你想听的 | 佩戴图 |
| 5 | 单边只有四点二克，趴着睡也不硌。 | 4.2g | 侧面细节 |
| 6 | 一次充电十二小时，通勤一周不用管。 | 12h 续航 | 充电盒 |
| 7 | 上个月，一万两千人做了同样的选择。 | 已售 12,000+ | 场景/口碑 |
| 8 | 今天下单立减一百，链接在下面。 | 立减 ¥100 | CTA 图 |

Note what shots 3, 5, 6 and 7 have in common: every claim is a number someone
could check. That is what makes a script land, and it is also what keeps it out
of trouble.
