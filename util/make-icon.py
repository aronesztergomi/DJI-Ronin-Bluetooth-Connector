#!/usr/bin/env python3
"""Draw app/AppIcon.icns and the iOS icons in app/AppIcon-iOS/.

One disc, split along a level horizon, its halves slid apart: motion around a
line that stays level. The geometry below is the source; the generated files
are committed so that a build needs no Pillow.

    pip3 install Pillow
    python3 util/make-icon.py
"""

import math
import pathlib
import subprocess
import tempfile

from PIL import Image, ImageDraw

SS = 8          # supersampling: PIL does not antialias shapes
GRID = 1024     # all geometry is in this space
PLATE = 824     # macOS plate inside the canvas; iOS fills it, Apple masks it

# ground, upper half, lower half
LIGHT = ("#0E5A50", "#D8F3E6", "#FF8B5E")
DARK = ("#0A1614", "#D8F3E6", "#FF8B5E")
TINTED = ("#000000", "#FFFFFF", "#9A9A9A")  # greyscale; iOS applies the tint

# radius, sideways offset of each half, half the gap between them
REGULAR = (300, 30, 20)
SMALL = (330, 45, 38)   # 32 px and below, where the regular gap closes up


def squircle(centre, half, n=5, steps=720):
    def axis(v):
        return math.copysign(abs(v) ** (2 / n), v)

    angles = (2 * math.pi * i / steps for i in range(steps))
    return [(centre + half * axis(math.cos(a)), centre + half * axis(math.sin(a)))
            for a in angles]


def render(px, colours, mac):
    ground, upper, lower = colours
    radius, shift, gap = SMALL if px <= 32 else REGULAR
    size = px * SS
    k = size / GRID
    plate = PLATE / GRID if mac else 1
    mid = size / 2

    image = Image.new("RGBA" if mac else "RGB", (size, size), (0, 0, 0, 0) if mac else ground)
    draw = ImageDraw.Draw(image)
    if mac:
        draw.polygon(squircle(mid, PLATE / 2 * k), fill=ground)

    r, dx, dy = (v * k * plate for v in (radius, shift, gap))
    for x, y, start, colour in ((mid + dx, mid - dy, 180, upper),
                                (mid - dx, mid + dy, 0, lower)):
        draw.pieslice([x - r, y - r, x + r, y + r], start, start + 180, fill=colour)
    # Box, not Lanczos, which overshoots and rings around the edges.
    return image.resize((px, px), Image.BOX)


def main():
    app = pathlib.Path(__file__).resolve().parent.parent / "app"

    with tempfile.TemporaryDirectory() as tmp:
        iconset = pathlib.Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for pt in (16, 32, 128, 256, 512):
            render(pt, LIGHT, True).save(iconset / f"icon_{pt}x{pt}.png")
            render(pt * 2, LIGHT, True).save(iconset / f"icon_{pt}x{pt}@2x.png")
        subprocess.run(["iconutil", "-c", "icns", str(iconset),
                        "-o", str(app / "AppIcon.icns")], check=True)

    ios = app / "AppIcon-iOS"
    ios.mkdir(exist_ok=True)
    for name, colours in (("light", LIGHT), ("dark", DARK), ("tinted", TINTED)):
        render(1024, colours, False).save(ios / f"{name}.png")


if __name__ == "__main__":
    main()
