#!/usr/bin/env python3
"""Render the newspaper-style SVGs and README.md for the GitHub profile.

GitHub shows README images through <img>, where SVGs cannot load web fonts,
so every piece of text is turned into outlines here. Each component is
written twice, for GitHub's light and dark themes.

    uv run --with fonttools --with uharfbuzz python scripts/render.py           # from scripts/data.json
    uv run --with fonttools --with uharfbuzz python scripts/render.py --fetch   # refresh the data with gh first

Fonts (all SIL Open Font License) are looked up in $FONT_DIR, then ~/Library/Fonts:
    FiraSans-Regular.ttf, FiraSans-Medium.ttf, FiraSans-SemiBold.ttf
        https://github.com/google/fonts/tree/main/ofl/firasans
    SourceSerif4.ttf, SourceSerif4-Italic.ttf  (the variable fonts, renamed)
        https://github.com/google/fonts/tree/main/ofl/sourceserif4
    NotoSerifCJKsc-Regular.otf, NotoSerifCJKsc-Bold.otf
        https://github.com/notofonts/noto-cjk/tree/main/Serif/OTF/SimplifiedChinese
"""
import argparse
import datetime as dt
import html
import io
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = ROOT / "scripts" / "data.json"
USER = "Link2theWorld"

# ---------------------------------------------------------------- content

SECTIONS = [
    ("network", "Network", "网络", [
        dict(key="kyuu", name="KYUU", repo="kyuu", kicker="Exposure management",
             rubric="They also serve who only stand and wait.",
             url="https://github.com/Link2theWorld/kyuu", site="https://link2theworld.github.io/kyuu/",
             zh="自托管 CTEM 平台", en="Self-hosted continuous threat exposure management",
             figure=dict(file="kyuu-panel-{theme}.webp",
                         alt="KYUU web console, overview: an intrusion with its attack path, the security score, "
                             "alerts by urgency and the server list, on demo data")),
        dict(key="mintyx", name="Mintyx", repo="mintyx", kicker="Proxy servers",
             rubric="A quiet roof in the cloud, without ever speaking to a terminal.",
             url="https://github.com/Link2theWorld/mintyx", site="https://link2theworld.github.io/mintyx/",
             zh="VPS 运维面板", en="Self-hosted Xray & NaiveProxy panel, one-click deploy"),
        dict(key="myntra", name="Myntra", repo="Myntra", kicker="Privacy",
             rubric="Every packet through the veil, or none at all.",
             url="https://github.com/Link2theWorld/Myntra", site="https://link2theworld.github.io/Myntra/",
             zh="防 IP 泄露的桌面代理客户端，自带服务器管理", en="Leak-proof proxy client for Windows & macOS, with server management built in",
             figure=dict(file="myntra-panel.webp",
                         alt="Myntra's panel for a server, drawn as a desktop: the visitors and lines windows "
                             "open over the wallpaper, app icons and the Dock around them, on demo data")),
    ]),
    ("sound", "Sound", "声音", [
        dict(key="mintaria", name="Mintaria", repo="Mintaria", kicker="Voice conversion", rubric=None,
             url="https://github.com/Link2theWorld/Mintaria", site="https://mintaria.mintryu.com/",
             zh="本地实时 AI 变声", en="Real-time AI voice changer for Windows & macOS"),
        dict(key="melorb", name="Melorb", repo=None, kicker="Audio routing", rubric=None,
             url="https://melorb.mintryu.com/", site=None,
             zh="音频路由、混音与效果工作站", en="Audio routing, mixing and effects for Windows & macOS",
             figure=dict(file="melorb-panel.webp",
                         alt="Melorb mix view: what the stream hears and what you hear as two bubbles, "
                             "with each source placed in one, both or neither")),
    ]),
    ("vision", "Vision", "影像", [
        dict(key="minteus", name="Minteus", repo="Minteus", kicker="Face swap", rubric=None,
             url="https://github.com/Link2theWorld/Minteus", site="https://bl.mintryu.com/",
             zh="实时 AI 换脸软件", en="Real-time AI face swap for Windows, with a virtual camera",
             # made by scripts/compare.py from the before/after demo on the site
             figure=dict(file="minteus-compare.webp",
                         alt="Minteus demo: a divider sweeps across one clip, the camera feed on its left "
                             "and the face-swapped feed on its right, labelled AI-generated",
                         zh="演示人物来自 Pexels 素材，换上的人物形象由 AI 生成",
                         en="Demo footage from Pexels; the face swapped in is AI-generated")),
    ]),
]
PROJECTS = [p for _, _, _, items in SECTIONS for p in items]

THEMES = {
    "light": dict(ink="#121212", ink2="#5C5C5C", hair="#D6D6D6", red="#E3120B", redtext="#E3120B",
                  blue="#006BA2", grid="#C5D0D8", box="#FFFFFF"),
    "dark": dict(ink="#E6EDF3", ink2="#9DA7B3", hair="#30363D", red="#E3120B", redtext="#FF5A4F",
                 blue="#3D9FE0", grid="#2D333B", box="#FFFFFF"),
}

# ---------------------------------------------------------------- type


def find_font(name):
    for d in (os.environ.get("FONT_DIR"), Path.home() / "Library/Fonts", "/Library/Fonts"):
        if d and (Path(d) / name).exists():
            return Path(d) / name
    sys.exit(f"missing font: {name} (see the docstring for where to get it)")


def num(v):
    s = f"{v:.1f}"
    s = s[:-2] if s.endswith(".0") else s
    return "0" if s == "-0" else s


class Face:
    def __init__(self, file, **axes):
        path = find_font(file)
        if axes:
            buf = io.BytesIO()
            instancer.instantiateVariableFont(TTFont(path), axes).save(buf)
            data = buf.getvalue()
        else:
            data = path.read_bytes()
        tt = TTFont(io.BytesIO(data), lazy=True)
        self.glyphs, self.order = tt.getGlyphSet(), tt.getGlyphOrder()
        self.upm = tt["head"].unitsPerEm
        self.hb = hb.Font(hb.Face(data))

    def shape(self, text):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.hb, buf, {"kern": True, "liga": True})
        return [(i.codepoint, p.x_advance, p.x_offset, p.y_offset)
                for i, p in zip(buf.glyph_infos, buf.glyph_positions)]

    def width(self, text, size, track=0.0):
        g = self.shape(text)
        return sum(a for _, a, _, _ in g) * size / self.upm + track * max(len(g) - 1, 0)

    def text(self, text, size, x, y, fill, track=0.0, anchor="start", extra=""):
        g, s = self.shape(text), size / self.upm
        x -= {"start": 0, "middle": 0.5, "end": 1}[anchor] * self.width(text, size, track)
        pen = SVGPathPen(self.glyphs, ntos=num)
        for gid, adv, xo, yo in g:
            self.glyphs[self.order[gid]].draw(TransformPen(pen, (s, 0, 0, -s, x + xo * s, y - yo * s)))
            x += adv * s + track
        return f'<path fill="{fill}"{extra} d="{pen.getCommands()}"/>'


def load_faces():
    global SANS, SANS_MED, SANS_SEMI, SERIF_LOGO, SERIF_HEAD, SERIF_IT, CJK, CJK_BOLD
    SANS = Face("FiraSans-Regular.ttf")
    SANS_MED = Face("FiraSans-Medium.ttf")
    SANS_SEMI = Face("FiraSans-SemiBold.ttf")
    SERIF_LOGO = Face("SourceSerif4.ttf", wght=700, opsz=60)
    SERIF_HEAD = Face("SourceSerif4.ttf", wght=700, opsz=32)
    SERIF_IT = Face("SourceSerif4-Italic.ttf", wght=400, opsz=18)
    CJK = Face("NotoSerifCJKsc-Regular.otf")
    CJK_BOLD = Face("NotoSerifCJKsc-Bold.otf")


def wrap(face, text, size, maxw):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and face.width(trial, size) > maxw:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


# ---------------------------------------------------------------- svg helpers


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="{num(h)}" fill="{fill}"{extra}/>'


def line(x1, y1, x2, y2, stroke, width=1):
    return (f'<path stroke="{stroke}" stroke-width="{width}" fill="none" '
            f'd="M{num(x1)} {num(y1)}L{num(x2)} {num(y2)}"/>')


def svg(w, h, title, body, style=""):
    t = html.escape(title)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{num(w)}" height="{num(h)}" '
            f'viewBox="0 0 {num(w)} {num(h)}" role="img" aria-label="{t}"><title>{t}</title>'
            f'{style}{"".join(body)}</svg>\n')


def ordinal(d):
    n = d.day
    suf = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{d:%b} {n}{suf}"


# ---------------------------------------------------------------- components

WIDE, COLUMN = 840, 600


def masthead(t):
    name, size = "Mint", 54
    bw, bh = round(SERIF_LOGO.width(name, size) + 60), 118
    b = [rect(0, 0, bw, bh, t["red"]),
         SERIF_LOGO.text(name, size, bw / 2, 77, t["box"], anchor="middle")]
    x = bw + 30
    headline, hsize = "Software for the network, sound and vision", 31
    assert x + SERIF_HEAD.width(headline, hsize) <= WIDE, "masthead headline too wide"
    b += [SANS_SEMI.text("NETWORK  ·  SOUND  ·  VISION", 12.5, x, 22, t["redtext"], track=1.6),
          SERIF_HEAD.text(headline, hsize, x, 68, t["ink"]),
          CJK.text("为网络、声音与影像而写的软件", 18, x, 104, t["ink2"])]
    y = 146
    b += [rect(0, y, WIDE, 3, t["ink"]), rect(0, y + 6, WIDE, 1, t["ink"])]
    for text, x, anchor in (("LINK2THEWORLD", 0, "start"), ("EST. 2021", WIDE / 2, "middle"),
                            ("KYUU.ME  ·  FAND.DEV", WIDE, "end")):
        b.append(SANS_MED.text(text, 11.5, x, y + 27, t["ink2"], track=1.4, anchor=anchor))
    b.append(rect(0, y + 38, WIDE, 1, t["hair"]))
    return svg(WIDE, y + 39, f"Mint — {headline}", b)


def section(t, en, zh):
    b = [rect(0, 0, WIDE, 1, t["ink"]), rect(0, 0, 44, 7, t["red"]),
         SERIF_HEAD.text(en, 28, 0, 46, t["ink"])]
    b.append(CJK_BOLD.text(zh, 22, SERIF_HEAD.width(en, 28) + 14, 45, t["ink2"]))
    return svg(WIDE, 58, f"{en} · {zh}", b)


def article(t, p, first):
    b, y = [], 0
    if not first:
        b.append(rect(0, 0, COLUMN, 1, t["hair"]))
        y = 24
    b.append(SANS_SEMI.text(p["kicker"].upper(), 12.5, 0, y + 13, t["redtext"], track=1.3))
    y += 49
    b.append(SERIF_HEAD.text(p["name"], 32, 0, y, t["ink"]))
    if p["rubric"]:
        for i, ln in enumerate(wrap(SERIF_IT, p["rubric"], 19, COLUMN)):
            y += 31 if i == 0 else 26
            b.append(SERIF_IT.text(ln, 19, 0, y, t["ink2"]))
    title = f'{p["name"]} — {p["kicker"]}' + (f'. {p["rubric"]}' if p["rubric"] else "")
    return svg(COLUMN, y + 9, title, b)


def nice_max(v):
    for step in (1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000):
        if math.ceil(v / step) <= 4:
            return step * math.ceil(v / step), step
    return v, v


ANIM = ('<style>@media (prefers-reduced-motion:no-preference){'
        '.v{transform-box:fill-box;transform-origin:50% 100%;animation:v .9s cubic-bezier(.2,.7,.2,1) both}'
        '.h{transform-box:fill-box;transform-origin:0 50%;animation:h .9s cubic-bezier(.2,.7,.2,1) both}'
        '.f{animation:f .6s ease-out both}'
        '@keyframes v{from{transform:scaleY(0)}}@keyframes h{from{transform:scaleX(0)}}'
        '@keyframes f{from{opacity:0}}}</style>')


def chart(t, data):
    b = [rect(0, 0, WIDE, 1, t["ink"]), rect(0, 0, 44, 7, t["red"]),
         SANS_SEMI.text("Hockey stick", 22, 0, 42, t["ink"]),
         SANS.text("Link2theWorld on GitHub", 16, 0, 66, t["ink2"])]

    # ---- panel A: contributions per month, the last twelve calendar months
    months = [(dt.date.fromisoformat(m + "-01"), n) for m, n in data["months"]]
    asof = dt.date.fromisoformat(data["asof"])
    left, right, top, base = 0, 520, 132, 356
    ymax, step = nice_max(max(n for _, n in months))
    slot = (right - left) / len(months)
    bar_w = slot * 0.62
    ypos = lambda v: base - v / ymax * (base - top)
    b.append(SANS_MED.text("Contributions per month", 14, left, 102, t["ink"]))
    v = 0
    while v <= ymax:
        y = ypos(v)
        if v:
            b.append(line(left, y, right, y, t["grid"]))
        b.append(SANS.text(f"{v:,.0f}", 12, left, y - 5, t["ink2"]))
        v += step
    xcenter = lambda i: left + slot * (i + 0.5)
    for i, (_, n) in enumerate(months):
        if n:
            h = base - ypos(n)
            b.append(rect(xcenter(i) - bar_w / 2, base - h, bar_w, h, t["blue"],
                          f' class="v" style="animation-delay:{i * 0.05:.2f}s"'))
    b.append(line(left, base + 0.5, right, base + 0.5, t["ink"], 1.2))
    for i, (m, _) in enumerate(months):
        b.append(SANS.text(f"{m:%b}", 12, xcenter(i), base + 19, t["ink2"], anchor="middle"))
        if m.month == 1 or i == 0:
            b.append(SANS.text(str(m.year), 12, xcenter(i), base + 34, t["ink2"], anchor="middle"))
    # launch annotations, latest first, stacked downward. Over a short bar the label sits above it,
    # left of a leader line down to the bar; beside a bar too tall for that, it sits to its left.
    launches = sorted(((dt.date.fromisoformat(data["repos"][p["repo"]]["created"]), p["name"])
                      for p in PROJECTS if p["repo"]), reverse=True)
    first = months[0][0]
    row = top + 12
    for k, (d, name) in enumerate(launches):
        i = min(max((d.year - first.year) * 12 + d.month - first.month, 0), len(months) - 1)
        x, bar_top = xcenter(i), ypos(months[i][1])
        above = bar_top - 8 >= row
        y = row
        row = y + 19
        label_x = x - 5 if above else x - bar_w / 2 - 7
        date = f"  {ordinal(d)}"
        dw = SANS.width(date, 12)
        g = [SANS.text(date, 12, label_x, y, t["ink2"], anchor="end"),
             SANS_MED.text(name, 12, label_x - dw, y, t["ink"], anchor="end")]
        if above:
            g.append(line(x, y - 4, x, bar_top - 3, t["ink2"], 0.8))
        b.append(f'<g class="f" style="animation-delay:{0.9 + k * 0.12:.2f}s">{"".join(g)}</g>')

    # ---- panel B: stars
    px = 590
    b.append(SANS_MED.text("Stars, by repository", 14, px, 102, t["ink"]))
    stars = sorted(((data["repos"][p["repo"]]["stars"], p["name"]) for p in PROJECTS if p["repo"]),
                   reverse=True)
    smax, _ = nice_max(stars[0][0])
    bx, bmax = px + 72, WIDE - 30 - (px + 72)
    rowh = (base - top) / len(stars)
    for k, (n, name) in enumerate(stars):
        cy = top + rowh * (k + 0.5)
        w = max(n / smax * bmax, 1.5)
        b.append(SANS.text(name, 13, px, cy + 4.5, t["ink"]))
        b.append(rect(bx, cy - 11, w, 22, t["blue"], f' class="h" style="animation-delay:{0.15 + k * 0.08:.2f}s"'))
        b.append(SANS.text(str(n), 12, bx + w + 6, cy + 4.5, t["ink2"],
                           extra=f' class="f" style="animation-delay:{0.7 + k * 0.08:.2f}s"'))
    b.append(line(bx - 0.5, top, bx - 0.5, base, t["ink"], 1.2))

    # ---- footnotes
    b += [SANS.text(f"Labels mark when each repository was created. Latest month to {ordinal(asof)} {asof.year}",
                    12, 0, 412, t["ink2"]),
          SANS.text("Source: GitHub", 12, 0, 430, t["ink2"])]
    total = sum(n for _, n in months)
    title = (f"Hockey stick: {total:,} GitHub contributions in the past twelve months, {months[-1][1]:,} of them "
             f"in {asof:%B} to the {ordinal(asof).split()[1]}; stars " + ", ".join(f"{name} {n}" for n, name in stars))
    return svg(WIDE, 438, title, b, ANIM)


def closing_rule(t):
    return svg(WIDE, 8, "", [rect(0, 0, WIDE, 1, t["ink"]), rect(0, 4, WIDE, 3, t["ink"])])


# ---------------------------------------------------------------- readme


def pic(name, alt):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">'
            f'<img alt="{html.escape(alt)}" src="assets/{name}-light.svg"></picture>')


def readme(alts):
    out = ["<!-- Generated by scripts/render.py. Edit the content there and re-run it. -->", "",
           pic("masthead", alts["masthead"]), ""]
    for key, en, zh, items in SECTIONS:
        out += ["<br>", "", pic(f"section-{key}", f"{en} · {zh}"), ""]
        for p in items:
            link = f'　·　<a href="{p["site"]}">Site ↗</a>' if p["site"] else ""
            out += [f'<a href="{p["url"]}">{pic(p["key"], alts[p["key"]])}</a>', "",
                    f'{p["zh"]}　<sub>{html.escape(p["en"])}{link}</sub>', ""]
            if f := p.get("figure"):  # screenshots from scripts/shots.py, the demo from scripts/compare.py
                img = f'<img src="assets/{f["file"].format(theme="light")}" width="{WIDE}" alt="{html.escape(f["alt"])}">'
                if "{theme}" in f["file"]:
                    img = (f'<picture><source media="(prefers-color-scheme: dark)" '
                           f'srcset="assets/{f["file"].format(theme="dark")}">{img}</picture>')
                out += [f'<a href="{p["site"] or p["url"]}">{img}</a>', ""]
                if f.get("zh"):
                    out += [f'<sub>{f["zh"]}　·　{html.escape(f["en"])}</sub>', ""]
    out += ["<br>", "", pic("chart", alts["chart"]), "", "<br>", "", pic("rule", ""), "",
            '<sub><a href="https://kyuu.me">kyuu.me</a>　·　<a href="mailto:i@fand.dev">i@fand.dev</a>　■</sub>', ""]
    return "\n".join(out)


# ---------------------------------------------------------------- data


def fetch():
    q = ("query($u:String!){user(login:$u){contributionsCollection{contributionCalendar"
         "{weeks{contributionDays{date contributionCount}}}}}}")
    cal = json.loads(subprocess.check_output(["gh", "api", "graphql", "-f", f"query={q}", "-f", f"u={USER}"]))
    days = [d for w in cal["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]
    asof = dt.date.fromisoformat(days[-1]["date"])
    keys = [f"{asof.year - (asof.month <= k):04d}-{(asof.month - 1 - k) % 12 + 1:02d}" for k in range(11, -1, -1)]
    months = {k: 0 for k in keys}
    for d in days:
        if d["date"][:7] in months:
            months[d["date"][:7]] += d["contributionCount"]
    repos = json.loads(subprocess.check_output(
        ["gh", "repo", "list", USER, "--limit", "300", "--json", "name,stargazerCount,createdAt"]))
    by_name = {r["name"]: r for r in repos}
    data = {
        "asof": asof.isoformat(),
        "months": [[k, n] for k, n in months.items()],
        "repos": {p["repo"]: {"stars": by_name[p["repo"]]["stargazerCount"],
                              "created": by_name[p["repo"]]["createdAt"][:10]}
                  for p in PROJECTS if p["repo"]},
    }
    DATA.write_text(json.dumps(data, indent=1) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="refresh scripts/data.json with the gh CLI first")
    args = ap.parse_args()
    if args.fetch:
        fetch()
    data = json.loads(DATA.read_text())
    load_faces()
    ASSETS.mkdir(exist_ok=True)
    alts = {}
    for theme, t in THEMES.items():
        files = {"masthead": masthead(t), "chart": chart(t, data), "rule": closing_rule(t)}
        for key, en, zh, items in SECTIONS:
            files[f"section-{key}"] = section(t, en, zh)
            for i, p in enumerate(items):
                files[p["key"]] = article(t, p, first=i == 0)
        for name, content in files.items():
            (ASSETS / f"{name}-{theme}.svg").write_text(content)
            alts[name] = html.unescape(content.split("<title>", 1)[1].split("</title>", 1)[0])
    (ROOT / "README.md").write_text(readme(alts))
    print("wrote", len(list(ASSETS.glob("*.svg"))), "svgs and README.md")


if __name__ == "__main__":
    main()
