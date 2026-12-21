#!/usr/bin/env python3
"""Render assets/minteus-compare.webp, the before/after demo from https://bl.mintryu.com/.

The site lets you drag a divider between the camera feed and the face-swapped feed. A README
cannot run that, so here the divider sweeps on its own, in the site's own styling, as an
animated WebP that loops with the clip.

    uv run --with pillow python scripts/compare.py MEDIA_DIR [--demo d1]

MEDIA_DIR holds the site's <demo>-before.mp4 and <demo>-after.mp4 (from https://bl.mintryu.com/media/).
Needs ffmpeg on PATH and the Hiragino Sans GB font that ships with macOS.
"""
import argparse
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "minteus-compare.webp"

W, H = 840, 472
FPS = 12.5
SWEEPS = 2             # full left-right cycles per loop of the clip
REACH = 0.36           # divider travels 50% ± 36% of the width
SS = 4                 # supersampling for the drawn overlay

INK = (30, 36, 64)
YELLOW = (242, 212, 107)
SHADE = (12, 13, 18, 158)
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def frames(path):
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"fps={FPS},scale={W}:{H}:flags=lanczos",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        while chunk := p.stdout.read(W * H * 3):
            if len(chunk) < W * H * 3:
                break
            yield Image.frombytes("RGB", (W, H), chunk)


def font(size):
    return ImageFont.truetype(FONT, size * SS, index=1)  # W6


def tag(draw, text, xy, anchor, fill, color):
    f = font(14)
    x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=f)
    w, h = x1 - x0 + 22 * SS, 26 * SS
    x, y = xy[0] * SS, xy[1] * SS
    if anchor == "right":
        x -= w
    if anchor == "bottom" or anchor == "bottom-right":
        y -= h
    if anchor == "bottom-right":
        x -= w
    draw.rounded_rectangle((x, y, x + w, y + h), radius=8 * SS, fill=fill)
    draw.text((x + w / 2, y + h / 2), text, font=f, fill=color, anchor="mm")


def overlay():
    """The fixed labels, drawn once."""
    big = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    tag(d, "摄像头拍到的", (16, 16), "left", SHADE, (255, 255, 255, 255))
    tag(d, "换脸后", (W - 16, 16), "right", YELLOW + (255,), INK + (255,))
    tag(d, "AI 生成", (W - 16, H - 16), "bottom-right", SHADE, (255, 255, 255, 255))
    return big.resize((W, H), Image.LANCZOS)


def handle():
    """The round grip that rides on the divider, 46 px square with the line excluded."""
    s = 46
    big = Image.new("RGBA", (s * SS, s * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    r, c = 20 * SS, s * SS / 2
    d.ellipse((c - r, c - r, c + r, c + r), fill=(255, 255, 255, 255), outline=INK + (255,), width=3 * SS)
    for side in (-1, 1):  # the "‹ ›" of the site, drawn: the font has no guillemets
        tip, back, h = c + side * 10 * SS, c + side * 4.5 * SS, 5.5 * SS
        d.line([(back, c - h), (tip, c), (back, c + h)], fill=INK + (255,), width=round(2.6 * SS), joint="curve")
    return big.resize((s, s), Image.LANCZOS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media", type=Path)
    ap.add_argument("--demo", default="d1")
    ap.add_argument("--quality", type=int, default=62)
    args = ap.parse_args()

    before = list(frames(args.media / f"{args.demo}-before.mp4"))
    after = list(frames(args.media / f"{args.demo}-after.mp4"))
    n = min(len(before), len(after))
    labels, grip = overlay(), handle()
    out = []
    for i in range(n):
        split = round(W * (0.5 + REACH * math.sin(2 * math.pi * SWEEPS * i / n)))
        f = after[i].copy()
        f.paste(before[i].crop((0, 0, split, H)), (0, 0))
        f = f.convert("RGBA")
        ImageDraw.Draw(f).rectangle((split - 1, 0, split + 1, H), fill=(255, 255, 255, 255))
        f.alpha_composite(labels)
        f.alpha_composite(grip, (split - grip.width // 2, H // 2 - grip.height // 2))
        out.append(f.convert("RGB"))
    out[0].save(OUT, save_all=True, append_images=out[1:], duration=round(1000 / FPS), loop=0,
                quality=args.quality, method=6)
    print(f"wrote {OUT.relative_to(ROOT)}: {n} frames, {OUT.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
