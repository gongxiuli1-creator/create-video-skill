#!/usr/bin/env python3
"""Generate placeholder product photos for the smoke test.

Deliberately not real photos, and deliberately three different aspect ratios
with flat borders -- that is exactly the messy input the frame styling exists to
normalise, so the smoke test exercises it.

    python3 make_placeholders.py && python3 ../../product-video/scripts/build_video.py storyboard.json
"""

from pathlib import Path

from PIL import Image, ImageDraw

SPECS = [("p1.jpg", (1200, 1200), (240, 240, 238)),
         ("p2.jpg", (1600, 900), (255, 255, 255)),
         ("p3.jpg", (900, 1400), (250, 248, 245))]

out_dir = Path(__file__).parent / "imgs"
out_dir.mkdir(exist_ok=True)

for name, (w, h), bg in SPECS:
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([w * 0.22, h * 0.22, w * 0.78, h * 0.78],
                        radius=int(min(w, h) * 0.08), fill=(28, 90, 160))
    d.ellipse([w * 0.36, h * 0.34, w * 0.64, h * 0.62], fill=(250, 196, 60))
    d.rectangle([w * 0.30, h * 0.66, w * 0.70, h * 0.71], fill=(255, 255, 255))
    img.save(out_dir / name, quality=92)
    print(out_dir / name)
