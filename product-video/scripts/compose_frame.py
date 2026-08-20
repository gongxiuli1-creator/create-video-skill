#!/usr/bin/env python3
"""Turn a raw product photo into a frame that belongs in a finished video.

Product shots arrive in whatever shape the photographer or the store listing
left them: square, white-background, 800px wide, inconsistent crops. Dropping
those straight onto a 1080x1920 canvas gives you letterboxing and a slideshow
that looks assembled rather than designed.

This module rebuilds each shot on a full-bleed canvas: a background derived from
the product itself (blurred fill), a brand gradient, or a scene image; the
product floated on top at a consistent size with rounded corners and a soft
shadow. Because every shot goes through the same treatment, the cuts between
them read as one piece.

Usage:
    python3 compose_frame.py product.jpg --out frame01.png --size 1080x1920 \
        --style ../assets/styles/tech-blue.json
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

DEFAULT_STYLE = {
    "background": {"type": "blur", "blur": 60, "darken": 0.35, "saturation": 1.1},
    "product": {
        "scale": 0.80,           # fraction of the canvas's shorter side to fill
        "anchor": "center",      # center | top | bottom
        "offset_y": 0.0,         # fraction of canvas height, negative moves up
        "radius": 32,            # rounded corner radius in px, 0 to disable
        "trim_white": True,      # crop the dead white margin listing photos carry
        "shadow": {"blur": 56, "opacity": 0.45, "dy": 26},
    },
    "vignette": 0.22,
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in (override or {}).items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return out


def load_style(spec: str | dict | None) -> dict:
    if spec is None:
        return dict(DEFAULT_STYLE)
    if isinstance(spec, dict):
        return _merge(DEFAULT_STYLE, spec)
    return _merge(DEFAULT_STYLE, json.loads(Path(spec).read_text(encoding="utf-8")))


def _hex(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def trim_uniform_border(img: Image.Image, tolerance: int = 14) -> Image.Image:
    """Crop a flat border (usually white studio background) if there is one.

    We keep a small margin so the product never touches the crop edge, and we
    bail out if the crop would remove almost everything -- that means the photo
    is flat overall, not bordered.
    """
    rgb = img.convert("RGB")
    corner = rgb.getpixel((0, 0))
    flat = Image.new("RGB", rgb.size, corner)
    diff = ImageChops.difference(rgb, flat).convert("L").point(lambda p: 255 if p > tolerance else 0)
    box = diff.getbbox()
    if not box:
        return img
    w, h = img.size
    if (box[2] - box[0]) * (box[3] - box[1]) < 0.08 * w * h:
        return img
    pad = int(0.02 * max(w, h))
    return img.crop((max(0, box[0] - pad), max(0, box[1] - pad),
                     min(w, box[2] + pad), min(h, box[3] + pad)))


def cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Scale to fill `size` completely, cropping the overflow (CSS object-fit: cover)."""
    return ImageOps.fit(img.convert("RGB"), size, method=Image.LANCZOS, centering=(0.5, 0.5))


def linear_gradient(size: tuple[int, int], c1: str, c2: str, angle: float) -> Image.Image:
    base = Image.linear_gradient("L").rotate(angle - 90, resample=Image.BICUBIC, expand=True)
    side = max(size)
    base = ImageOps.fit(base, (side, side), method=Image.BICUBIC).resize(size, Image.BICUBIC)
    return ImageOps.colorize(base, _hex(c1), _hex(c2)).convert("RGB")


def build_background(product: Image.Image, size: tuple[int, int], spec: dict) -> Image.Image:
    kind = spec.get("type", "blur")
    if kind == "solid":
        bg = Image.new("RGB", size, _hex(spec.get("color", "#111111")))
    elif kind == "gradient":
        colors = spec.get("colors", ["#0F172A", "#1E3A8A"])
        bg = linear_gradient(size, colors[0], colors[-1], spec.get("angle", 135))
    elif kind == "image":
        bg = cover(Image.open(spec["file"]), size)
        if spec.get("blur"):
            bg = bg.filter(ImageFilter.GaussianBlur(spec["blur"]))
    else:  # blur: derive the background from the product photo itself
        bg = cover(product, size).filter(ImageFilter.GaussianBlur(spec.get("blur", 60)))

    if spec.get("saturation", 1.0) != 1.0:
        from PIL import ImageEnhance
        bg = ImageEnhance.Color(bg).enhance(spec["saturation"])
    darken = float(spec.get("darken", 0.0))
    if darken > 0:
        bg = Image.blend(bg, Image.new("RGB", size, (0, 0, 0)), darken)
    return bg


def rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1],
                                           radius=radius, fill=255)
    return mask


def apply_vignette(img: Image.Image, strength: float) -> Image.Image:
    if strength <= 0:
        return img
    w, h = img.size
    small = (max(64, w // 8), max(64, h // 8))
    mask = Image.new("L", small, 0)
    d = ImageDraw.Draw(mask)
    steps = 48
    for i in range(steps):
        f = i / steps
        inset = f * 0.55
        d.ellipse([small[0] * (inset - 0.25), small[1] * (inset - 0.25),
                   small[0] * (1 - inset + 0.25), small[1] * (1 - inset + 0.25)],
                  fill=int(255 * (1 - f)))
    mask = mask.resize(img.size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(w // 40))
    dark = Image.new("RGB", img.size, (0, 0, 0))
    return Image.composite(img, Image.blend(img, dark, strength), mask)


def compose(product_path: str | Path, out_path: str | Path, size: tuple[int, int],
            style: dict | None = None) -> Path:
    st = load_style(style)
    product = Image.open(product_path)
    if product.mode not in ("RGB", "RGBA"):
        product = product.convert("RGBA" if "A" in product.mode else "RGB")

    p_cfg = st["product"]
    if p_cfg.get("trim_white", True) and product.mode == "RGB":
        product = trim_uniform_border(product)

    canvas = build_background(product, size, st["background"])

    # Size the product against the shorter canvas edge so portrait and landscape
    # canvases give the product the same visual weight.
    target = int(min(size) * float(p_cfg.get("scale", 0.8)))
    pw, ph = product.size
    ratio = min(target / pw, target / ph, (size[1] * 0.82) / ph)
    layer = product.resize((max(1, int(pw * ratio)), max(1, int(ph * ratio))), Image.LANCZOS)
    lw, lh = layer.size

    alpha = layer.split()[-1] if layer.mode == "RGBA" else Image.new("L", layer.size, 255)
    radius = int(p_cfg.get("radius", 0))
    if radius > 0:
        alpha = ImageChops.multiply(alpha, rounded_mask(layer.size, radius))

    anchor = p_cfg.get("anchor", "center")
    y_center = {"top": size[1] * 0.34, "bottom": size[1] * 0.64}.get(anchor, size[1] * 0.5)
    y_center += float(p_cfg.get("offset_y", 0.0)) * size[1]
    x = int((size[0] - lw) / 2)
    y = int(y_center - lh / 2)

    shadow_cfg = p_cfg.get("shadow") or {}
    if shadow_cfg.get("opacity", 0) > 0:
        blur = int(shadow_cfg.get("blur", 48))
        pad = blur * 3
        sh = Image.new("L", (lw + pad * 2, lh + pad * 2), 0)
        sh.paste(alpha, (pad, pad))
        sh = sh.filter(ImageFilter.GaussianBlur(blur))
        sh = sh.point(lambda p: int(p * float(shadow_cfg.get("opacity", 0.45))))
        canvas.paste(Image.new("RGB", sh.size, (0, 0, 0)),
                     (x - pad, y - pad + int(shadow_cfg.get("dy", 20))), sh)

    canvas.paste(layer.convert("RGB"), (x, y), alpha)
    canvas = apply_vignette(canvas, float(st.get("vignette", 0.0)))

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=95)
    return out_path


def parse_size(s: str) -> tuple[int, int]:
    w, h = s.lower().split("x")
    return int(w), int(h)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1080x1920", help="WxH, e.g. 1920x1080")
    ap.add_argument("--style", help="path to a style JSON (see assets/styles/)")
    ap.add_argument("--scale", type=float, help="override product scale, 0-1")
    args = ap.parse_args()

    style = load_style(args.style)
    if args.scale:
        style["product"]["scale"] = args.scale
    print(compose(args.image, args.out, parse_size(args.size), style))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
