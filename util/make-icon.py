#!/usr/bin/env python3
"""Draw app/AppIcon.icns.

The icon is the gimbal seen head-on: three rings, one per axis, around the
camera they carry. Pan is the upright ring, tilt the one foreshortened
horizontally, roll the one foreshortened vertically — the same three axes the
protocol sends as three signed 16-bit words, in that order.

Kept as a script rather than a checked-in image nobody can edit: the geometry
below is the source, and `python3 util/make-icon.py` is the build step.

Needs Pillow. Everything else is in the OS:

    pip3 install Pillow
    python3 util/make-icon.py
"""

import math
import pathlib
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

# Rendered large and downsampled, because PIL's own stroking is not
# antialiased. 4x is enough to hide it at every size we emit.
SS = 4
CANVAS = 1024

# Big Sur proportions: the rounded square sits inside the canvas rather than
# filling it, so the icon lines up with every other icon in the Dock.
PLATE = 824
RADIUS = 185

TOP = (34, 48, 68)        # plate gradient, top
BOTTOM = (11, 16, 22)     # plate gradient, bottom
PAN = (79, 209, 232)      # yaw   — upright ring
TILT = (245, 166, 35)     # pitch — squashed horizontally
ROLL = (200, 107, 255)    # roll  — squashed vertically
CAMERA = (255, 255, 255)

SIZES = [16, 32, 64, 128, 256, 512, 1024]


def plate(size):
    """The rounded square, with a vertical gradient and a lit top edge."""
    gradient = Image.new("RGB", (1, size))
    for y in range(size):
        t = y / max(size - 1, 1)
        # Eased so the light stays in the top third rather than washing out
        # the middle, which is where the rings go.
        t = t ** 0.72
        gradient.putpixel((0, y), tuple(
            round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)
        ))
    gradient = gradient.resize((size, size), Image.NEAREST)

    mask = Image.new("L", (size, size), 0)
    inset = round((CANVAS - PLATE) / 2 / CANVAS * size)
    ImageDraw.Draw(mask).rounded_rectangle(
        [inset, inset, size - inset - 1, size - inset - 1],
        radius=round(RADIUS / CANVAS * size),
        fill=255,
    )

    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(gradient, (0, 0), mask)
    return out, mask


def ring(layer, centre, rx, ry, width, colour, alpha=255, start=0, end=360):
    cx, cy = centre
    box = [cx - rx, cy - ry, cx + rx, cy + ry]
    ImageDraw.Draw(layer).arc(box, start, end, fill=colour + (alpha,), width=width)


def draw(size):
    icon, mask = plate(size)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    k = size / CANVAS
    cx = cy = size / 2
    r = 250 * k                      # outer ring radius
    stroke = max(1, round(34 * k))

    # Roll and tilt first, so the upright pan ring reads as the front one.
    ring(layer, (cx, cy), r * 0.97, r * 0.34, stroke, ROLL, 235)
    ring(layer, (cx, cy), r * 0.34, r * 0.97, stroke, TILT, 235)

    # Pan: broken at the top, which keeps the three rings separable at 16px
    # and gives the glyph an orientation.
    ring(layer, (cx, cy), r, r, stroke, PAN, start=300, end=240)

    # The camera, with a soft aperture ring so it is not a flat dot.
    d = 86 * k
    ImageDraw.Draw(layer).ellipse([cx - d, cy - d, cx + d, cy + d],
                                  fill=CAMERA + (255,))
    inner = 40 * k
    ImageDraw.Draw(layer).ellipse([cx - inner, cy - inner, cx + inner, cy + inner],
                                  fill=TOP + (255,))

    icon.alpha_composite(layer)
    # Clip anything that overhangs the plate's rounded corners.
    icon.putalpha(Image.composite(icon.getchannel("A"), Image.new("L", icon.size, 0), mask))
    return icon


def render(size):
    big = draw(size * SS)
    return big.resize((size, size), Image.LANCZOS)


def main():
    root = pathlib.Path(__file__).resolve().parent.parent
    out = root / "app" / "AppIcon.icns"

    if shutil.which("iconutil") is None:
        sys.exit("iconutil not found — this needs macOS")

    with tempfile.TemporaryDirectory() as tmp:
        iconset = pathlib.Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        for size in SIZES:
            image = render(size)
            if size <= 512:
                image.save(iconset / f"icon_{size}x{size}.png")
            if size >= 32:
                half = size // 2
                image.save(iconset / f"icon_{half}x{half}@2x.png")
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(out)],
            check=True,
        )

    print(f"wrote {out.relative_to(root)} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
