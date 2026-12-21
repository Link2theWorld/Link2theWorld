#!/usr/bin/env python3
"""Fetch the product screenshots from their own repositories and write them to assets/ as WebP.

Each is scaled to at most twice the README width, so it stays sharp on high-density screens,
and gets a one-pixel hairline frame in the theme's rule colour, so a pale screenshot does not
dissolve into GitHub's page. Screenshots that exist in both themes are written twice.

    uv run --with pillow python scripts/shots.py [--local DIR]   # needs the gh CLI

A source with no repository is a local file: the Myntra panel desktop comes from the promo set
rendered offscreen on demo data on 2026-12-13, which lives in no repository. Pass the folder
that holds it with --local; without it that shot is left as it is.
"""
import argparse
import io
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
USER = "Link2theWorld"
SHOW = 840                                  # width the README shows them at
HAIR = {"light": "#D6D6D6", "dark": "#30363D"}  # render.py's THEMES[...]["hair"]

# output file -> (repository or None for a local file, path, theme whose hairline to use)
SHOTS = {
    "kyuu-panel-light.webp": ("kyuu", "docs/brand/dashboard-light.png", "light"),
    "kyuu-panel-dark.webp": ("kyuu", "docs/brand/dashboard-dark.png", "dark"),
    "myntra-panel.webp": (None, "myntra-4_desktop-raw.png", "light"),
    "melorb-panel.webp": ("melorb-app", "docs/assets/img/mix-zh.webp", "light"),
}


def fetch(repo, path):
    raw = subprocess.check_output(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                                   f"repos/{USER}/{repo}/contents/{path}"])
    return Image.open(io.BytesIO(raw)).convert("RGB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", type=Path, help="folder holding the shots that live in no repository")
    args = ap.parse_args()
    for out, (repo, path, theme) in SHOTS.items():
        if repo is None:
            if not args.local:
                print(f"{out}: kept as is (no --local)")
                continue
            im, repo = Image.open(args.local / path).convert("RGB"), "local"
        else:
            im = fetch(repo, path)
        if im.width > 2 * SHOW:
            im = im.resize((2 * SHOW, round(im.height * 2 * SHOW / im.width)), Image.LANCZOS)
        px = max(1, round(im.width / SHOW))  # one CSS pixel at the shown width
        ImageDraw.Draw(im).rectangle((0, 0, im.width - 1, im.height - 1), outline=HAIR[theme], width=px)
        im.save(ASSETS / out, quality=90, method=6)
        print(f"{out}: {im.width}x{im.height}, {(ASSETS / out).stat().st_size // 1024} KB  <- {repo}/{path}")


if __name__ == "__main__":
    main()
