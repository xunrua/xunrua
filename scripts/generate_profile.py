#!/usr/bin/env python3
"""
xunrua profile README: "mochi garden" SVG generator

Fetches GitHub contribution + language data via GraphQL and renders light and
dark variants of two animated cards:
  1. assets/v1/hero-{light,dark}.svg     (last 20 weeks as a crowd of bouncing mochi)
  2. assets/v1/toolbox-{light,dark}.svg  (stack chips + language bar)

Zero external Python dependencies (stdlib only).
"""


from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "v1"
DATA_FILE = ROOT / "data" / "telemetry.json"
DEFAULT_USER = "xunrua"

# Languages that aren't "what I write": markup, styling, build and shell glue.
NON_CODE_LANGS = {
    "CSS", "SCSS", "Sass", "Less", "Stylus", "HTML", "Pug", "Handlebars", "EJS",
    "Makefile", "Dockerfile", "Shell", "PowerShell", "Batchfile", "Inno Setup", "Nix",
}
MIN_REPO_BYTES = 2048  # skip empty / stub repos

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    repositories(first: 60, ownerAffiliations: OWNER, isFork: false, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
            weekday
          }
        }
      }
    }
  }
}
"""



def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def fetch_github_telemetry(login: str, token: str) -> dict[str, Any]:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "xunrua-profile/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "errors" in body and body["errors"]:
        raise RuntimeError(f"GitHub GraphQL errors: {body['errors']}")
    user = body["data"]["user"]
    if not user:
        raise RuntimeError(f"User {login!r} not found")

    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]

    # Aggregate repository languages. Each repo gets one equal vote, split by
    # its own byte mix, so a single large (often vendored) repo can't dominate.
    # Markup / config / build languages are ignored.
    lang_share: dict[str, float] = {}
    lang_colors: dict[str, str] = {}
    for repo in user["repositories"]["nodes"]:
        if repo["name"].lower() == user["login"].lower():
            continue  # the profile repo itself (this generator) isn't real work
        sizes = {
            e["node"]["name"]: int(e["size"])
            for e in repo["languages"]["edges"]
            if e["node"]["name"] not in NON_CODE_LANGS
        }
        repo_bytes = sum(sizes.values())
        if repo_bytes < MIN_REPO_BYTES:
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in sizes:
                lang_share[name] = lang_share.get(name, 0.0) + sizes[name] / repo_bytes
                lang_colors[name] = edge["node"].get("color") or "#94A3B8"

    total_share = sum(lang_share.values())
    ranked = sorted(lang_share.items(), key=lambda kv: -kv[1])
    languages: list[dict[str, Any]] = []
    if total_share > 0:
        for name, share in ranked[:5]:
            languages.append({"name": name, "pct": round(share * 100.0 / total_share, 1), "color": lang_colors[name]})
        rest = round(100.0 - sum(l["pct"] for l in languages), 1)
        if len(ranked) > 5 and rest >= 0.5:
            languages.append({"name": "Other", "pct": rest, "color": "#94A3B8"})

    now_utc8 = dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
    return {
        "login": user["login"],
        "name": user.get("name") or user["login"],
        "bio": (user.get("bio") or "").strip(),
        "repoCount": int(user["repositories"]["totalCount"]),
        "totalContributions": int(cal["totalContributions"]),
        "days": days,
        "languages": languages,
        "observedAt": now_utc8.strftime("%Y.%m.%d"),
    }


# ---------------------------------------------------------------------------
# Visual system: "mochi garden"
# ---------------------------------------------------------------------------
# Each day of the last 20 weeks is a little mochi; more commits = plumper
# mochi. Soft pastel, no outlines. All motion is CSS inside the SVG, which
# GitHub keeps when it renders README images.

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg1": "#FFF8FB", "bg2": "#F4F6FF",
        "ink": "#2F2A4A", "ink2": "#7C7696", "muted": "#B3ADC6",
        "seed": "#ECE4F0", "shadow": "#E9DDF0",
        "pill": "#FFFFFF", "pill_ink": "#5D5679",
        "spark": "#FFC2D8",
    },
    "dark": {
        "bg1": "#17162B", "bg2": "#1D1A35",
        "ink": "#F7F3FF", "ink2": "#B4ADD0", "muted": "#6E6890",
        "seed": "#2C2849", "shadow": "#0F0E1F",
        "pill": "#26223F", "pill_ink": "#D9D3F2",
        "spark": "#FF9EC4",
    },
}

# Mochi flavours by activity level (1..4). Same in both modes: they glow on dark.
MOCHI = ["#FFF0E4", "#FFDCE8", "#FFC2D6", "#FFA6C4"]
FACE = "#3B2F4F"
BLUSH = "#FF7FA8"
LEAF = "#8FD6A4"

FONT_ROUND = "ui-rounded, 'SF Pro Rounded', 'Arial Rounded MT Bold', 'Varela Round', 'PingFang SC', 'Microsoft YaHei', sans-serif"
FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"

TOOLBOX = [
    ("前端", ["TypeScript", "React", "Vue", "Three.js"]),
    ("后端", ["Go", "NestJS", "Rust"]),
    ("客户端", ["Electron", "Kotlin", "HarmonyOS"]),
    ("工程", ["Docker", "Actions", "Vite"]),
]
PASTEL = ["#FFD9E6", "#E3DCFF", "#D5F1FF", "#D8F5E3", "#FFF1CC", "#F1E4FF"]


def compute_metrics(data: dict[str, Any]) -> dict[str, Any]:
    days: list[dict[str, Any]] = data.get("days", [])
    counts = [int(d["contributionCount"]) for d in days]

    # Current streak; today may still be 0 if nothing has been pushed yet.
    streak = 0
    for idx, cnt in enumerate(reversed(counts)):
        if cnt > 0:
            streak += 1
        elif idx == 0:
            continue
        else:
            break

    return {"streak": streak, "total_7d": sum(counts[-7:]), "today": counts[-1] if counts else 0}


def last_weeks(days: list[dict[str, Any]], weeks: int) -> list[list[int | None]]:
    """Columns of 7 (Sun..Sat) for the last `weeks` weeks; future days are None."""
    by_date = {d["date"]: int(d["contributionCount"]) for d in days}
    last = dt.date.fromisoformat(days[-1]["date"])
    end_sun = last - dt.timedelta(days=(last.weekday() + 1) % 7)
    start = end_sun - dt.timedelta(weeks=weeks - 1)
    cols = []
    for w in range(weeks):
        col = []
        for r in range(7):
            day = start + dt.timedelta(days=w * 7 + r)
            col.append(None if day > last else by_date.get(day.isoformat(), 0))
        cols.append(col)
    return cols


def quartile_levels(values: list[int]) -> list[int]:
    """GitHub-style levels: 0 for none, 1..4 by quartile of non-zero days."""
    nz = sorted(v for v in values if v > 0)
    if not nz:
        return [0] * len(values)
    q = [nz[int(len(nz) * f) - 1 if int(len(nz) * f) > 0 else 0] for f in (0.25, 0.5, 0.75)]
    out = []
    for v in values:
        if v <= 0:
            out.append(0)
        else:
            out.append(1 + sum(1 for t in q if v > t))
    return out


def mochi(w: float, color: str, face: str = "dot", leaf: bool = False, blink_delay: float | None = None) -> str:
    """A mochi drawn with its base centre at (0, 0)."""
    h = w * 0.8
    hw = w / 2
    body = f"M{-hw:.2f} 0 C{-hw:.2f} {-h * 1.28:.2f} {hw:.2f} {-h * 1.28:.2f} {hw:.2f} 0 Q0 {h * 0.1:.2f} {-hw:.2f} 0Z"
    ex, ey, er = w * 0.17, -h * 0.42, max(0.9, w * 0.055)
    parts = [
        f'<ellipse cx="0" cy="{h * 0.04:.2f}" rx="{hw * 0.9:.2f}" ry="{max(1.2, h * 0.09):.2f}" class="sh"/>',
        f'<path d="{body}" fill="{color}"/>',
        f'<ellipse cx="{-w * 0.2:.2f}" cy="{-h * 0.78:.2f}" rx="{w * 0.12:.2f}" ry="{w * 0.07:.2f}" fill="#fff" fill-opacity=".75" transform="rotate(-25 {-w * 0.2:.2f} {-h * 0.78:.2f})"/>',
    ]
    if face == "happy":
        sw = max(0.9, w * 0.05)
        parts.append(
            f'<path d="M{-ex - er * 1.4:.2f} {ey + er * 0.6:.2f} q{er * 1.4:.2f} {-er * 2:.2f} {er * 2.8:.2f} 0 '
            f'M{ex - er * 1.4:.2f} {ey + er * 0.6:.2f} q{er * 1.4:.2f} {-er * 2:.2f} {er * 2.8:.2f} 0" '
            f'fill="none" stroke="{FACE}" stroke-width="{sw:.2f}" stroke-linecap="round"/>'
        )
    else:
        cls = ' class="blink"' if blink_delay is not None else ""
        style = f' style="animation-delay:{blink_delay:.2f}s"' if blink_delay is not None else ""
        parts.append(
            f'<g{cls}{style}><circle cx="{-ex:.2f}" cy="{ey:.2f}" r="{er:.2f}" fill="{FACE}"/>'
            f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="{er:.2f}" fill="{FACE}"/></g>'
        )
    if w >= 12:
        parts.append(
            f'<ellipse cx="{-w * 0.3:.2f}" cy="{ey + h * 0.17:.2f}" rx="{w * 0.08:.2f}" ry="{w * 0.045:.2f}" fill="{BLUSH}" fill-opacity=".45"/>'
            f'<ellipse cx="{w * 0.3:.2f}" cy="{ey + h * 0.17:.2f}" rx="{w * 0.08:.2f}" ry="{w * 0.045:.2f}" fill="{BLUSH}" fill-opacity=".45"/>'
        )
        parts.append(
            f'<path d="M{-w * 0.05:.2f} {ey + h * 0.13:.2f} q{w * 0.05:.2f} {w * 0.05:.2f} {w * 0.1:.2f} 0" '
            f'fill="none" stroke="{FACE}" stroke-width="{max(0.8, w * 0.035):.2f}" stroke-linecap="round"/>'
        )
    if leaf:
        parts.append(
            f'<path d="M{w * 0.02:.2f} {-h * 1.02:.2f} c{w * 0.08:.2f} {-w * 0.3:.2f} {w * 0.42:.2f} {-w * 0.34:.2f} {w * 0.46:.2f} {-w * 0.2:.2f} '
            f'c{-w * 0.08:.2f} {w * 0.18:.2f} {-w * 0.3:.2f} {w * 0.26:.2f} {-w * 0.46:.2f} {w * 0.2:.2f}Z" fill="{LEAF}"/>'
        )
    return "".join(parts)


def sparkle(x: float, y: float, s: float, color: str, delay: float) -> str:
    return (
        f'<g transform="translate({x} {y}) scale({s})"><path class="tw" style="animation-delay:{delay:.2f}s" '
        f'd="M0 -8 Q1 -1 8 0 Q1 1 0 8 Q-1 1 -8 0 Q-1 -1 0 -8Z" fill="{color}"/></g>'
    )


BASE_CSS = """
.sh{fill:var(--sh)}
.m{animation:hop 4.2s cubic-bezier(.3,.7,.4,1) infinite}
@keyframes hop{0%,46%,100%{transform:none}8%{transform:scale(1.14,.84)}18%{transform:translateY(-7px) scale(.92,1.1)}28%{transform:scale(1.08,.92)}36%{transform:none}}
.blink{transform-box:fill-box;transform-origin:center;animation:blink 5.3s infinite}
@keyframes blink{0%,94%,100%{transform:none}96.5%{transform:scaleY(.1)}}
.tw{transform-box:fill-box;transform-origin:center;animation:tw 2.8s ease-in-out infinite}
@keyframes tw{0%,100%{transform:scale(.3);opacity:.2}50%{transform:none;opacity:1}}
.in{animation:in .9s cubic-bezier(.2,1.2,.4,1) both}
@keyframes in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.float{animation:float 3s ease-in-out infinite}
.say{transform-box:fill-box;transform-origin:0 100%;animation:say 6s ease-in-out infinite}
@keyframes say{0%,52%,100%{opacity:0;transform:scale(.5)}58%,88%{opacity:1;transform:none}}
.halo{transform-box:fill-box;transform-origin:center;animation:halo 2.4s ease-out infinite}
@keyframes halo{0%{transform:scale(.6);opacity:.7}100%{transform:scale(1.7);opacity:0}}
@keyframes float{50%{transform:translateY(-4px)}}
"""


def render_hero_svg(data: dict[str, Any], metrics: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w, h = 840, 330
    weeks = 16
    cols = last_weeks(data["days"], weeks)
    flat = [v for col in cols for v in col if v is not None]
    lv_iter = iter(quartile_levels(flat))
    leaf_cut = sorted(flat, reverse=True)[min(5, len(flat) - 1)] if flat else 0

    gx, gy, cw, rh = 448.0, 84.0, 23.0, 25.0
    last_ci = len(cols) - 1
    last_r = max(r for r, v in enumerate(cols[-1]) if v is not None)
    field = []
    for ci, col in enumerate(cols):
        for r, v in enumerate(col):
            if v is None:
                continue
            lv = next(lv_iter)
            x, y = gx + ci * cw, gy + r * rh
            delay = ci * 0.09 + r * 0.035
            if ci == last_ci and r == last_r:
                today_xy = (x, y)
                continue
            if lv == 0:
                field.append(f'<circle cx="{x:.1f}" cy="{y - 3:.1f}" r="2.4" fill="{c["seed"]}"/>')
                continue
            size = [11.0, 14.0, 17.0, 20.0][lv - 1]
            # deterministic sprinkle of happy faces among the busiest days
            top = v > leaf_cut
            face = "happy" if top or (lv == 4 and (ci * 7 + r) % 4 == 0) else "dot"
            blink = ((ci * 13 + r * 7) % 50) / 10.0 if face == "dot" and lv >= 2 else None
            field.append(
                f'<g transform="translate({x:.1f} {y:.1f})"><g class="m" style="animation-delay:{delay:.2f}s">'
                f'{mochi(size, MOCHI[lv - 1], face=face, leaf=top, blink_delay=blink)}</g></g>'
            )

    tx, ty = today_xy
    today_n = metrics["today"]
    field.append(
        f'<g transform="translate({tx:.1f} {ty:.1f})"><g class="m" style="animation-delay:{last_ci * 0.09:.2f}s">'
        f'{mochi(19, "#FFC2D6", face="dot", blink_delay=0.4)}</g></g>'
    )
    field.insert(0, f'<circle class="halo" cx="{tx:.1f}" cy="{ty - 8:.1f}" r="12" fill="none" stroke="#FF8DB4" stroke-width="2"/>')

    name = esc(data.get("login", "xunrua"))
    sub = " · ".join(p for p in [data.get("name", ""), data.get("bio", "")] if p)
    total = int(data.get("totalContributions", 0))

    pills = [(f"{total:,}", "commits this year"), (f"{metrics['streak']}", "day streak")]
    pill_svg = []
    px = 44.0
    for i, (num, lab) in enumerate(pills):
        pw_ = len(num) * 9.6 + len(lab) * 6.3 + 34
        pill_svg.append(
            f'<g class="in" style="animation-delay:{0.35 + i * 0.12:.2f}s">'
            f'<rect x="{px:.1f}" y="224" width="{pw_:.1f}" height="32" rx="16" fill="{c["pill"]}"/>'
            f'<circle cx="{px + 16:.1f}" cy="240" r="4" fill="{MOCHI[2 + i % 2]}"/>'
            f'<text x="{px + 27:.1f}" y="245" font-family="{FONT_ROUND}" font-size="15" font-weight="800" fill="{c["ink"]}">{num}'
            f'<tspan dx="5" font-family="{FONT_SANS}" font-size="12" font-weight="500" fill="{c["ink2"]}">{esc(lab)}</tspan></text></g>'
        )
        px += pw_ + 10

    sparks = "".join(
        sparkle(x, y, s, c["spark"], d)
        for x, y, s, d in [(300, 44, 0.7, 0), (812, 40, 0.55, 1.1), (318, 268, 0.5, 0.6), (26, 300, 0.5, 1.7), (560, 30, 0.45, 2.2)]
    )

    # Legend: small mochi of each size
    legend = []
    lx = gx - 8
    ly = gy + 7 * rh + 30
    legend.append(f'<text x="{lx:.1f}" y="{ly + 4:.1f}" font-family="{FONT_SANS}" font-size="11" fill="{c["ink2"]}">一只团子 = 一天 · 越圆越多 commit · <tspan fill="#FF8DB4">今天 +{today_n}</tspan></text>')
    lx2 = gx + (weeks - 1) * cw - 78
    legend.append(f'<circle cx="{lx2:.1f}" cy="{ly:.1f}" r="2.4" fill="{c["seed"]}"/>')
    for i, s in enumerate([11.0, 14.0, 17.0, 20.0]):
        legend.append(f'<g transform="translate({lx2 + 14 + i * 22:.1f} {ly + 6:.1f})">{mochi(s * 0.8, MOCHI[i], leaf=i == 3)}</g>')

    # Mascot perched on the end of the name
    perch_x = 44 + 188 + 26
    mascot = (
        f'<g transform="translate({perch_x} 164)"><g class="m" style="animation-delay:.2s">'
        f'{mochi(34, "#FFD9E6", face="dot", leaf=True, blink_delay=1.0)}</g>'
        f'<g class="say"><path d="M6 -58 h42 a10 10 0 0 1 10 10 v4 a10 10 0 0 1 -10 10 h-30 l-8 7 l1 -7 h-5 a10 10 0 0 1 -10 -10 v-4 a10 10 0 0 1 10 -10z" fill="{c["pill"]}"/>'
        f'<text x="27" y="-41" text-anchor="middle" font-family="{FONT_ROUND}" font-size="12" font-weight="800" fill="#FF8DB4">biu~</text></g></g>'
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{name}: the last 20 weeks of commits as a garden of mochi">
<style>
:root{{--sh:{c['shadow']}}}
{BASE_CSS}
</style>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['bg1']}"/><stop offset="1" stop-color="{c['bg2']}"/></linearGradient>
  <clipPath id="card"><rect width="{w}" height="{h}" rx="28"/></clipPath>
  <radialGradient id="glowA" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFC6DA" stop-opacity="{'.55' if mode == 'light' else '.18'}"/><stop offset="1" stop-color="#FFC6DA" stop-opacity="0"/></radialGradient>
  <radialGradient id="glowB" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#C9D6FF" stop-opacity="{'.6' if mode == 'light' else '.2'}"/><stop offset="1" stop-color="#C9D6FF" stop-opacity="0"/></radialGradient>
</defs>
<rect width="{w}" height="{h}" rx="28" fill="url(#bg)"/>
<g clip-path="url(#card)"><circle cx="120" cy="60" r="180" fill="url(#glowA)"/>
<circle cx="760" cy="300" r="220" fill="url(#glowB)"/></g>
{sparks}

<text class="in" x="46" y="104" font-family="{FONT_ROUND}" font-size="15" font-weight="700" fill="{c['ink2']}">hello, i'm</text>
<text class="in" style="animation-delay:.1s" x="44" y="164" font-family="{FONT_ROUND}" font-size="58" font-weight="800" letter-spacing="-1" textLength="188" lengthAdjust="spacingAndGlyphs" fill="{c['ink']}">{name}</text>
{mascot}
<text class="in" style="animation-delay:.2s" x="46" y="198" font-family="{FONT_SANS}" font-size="14" fill="{c['ink2']}">{esc(sub)}</text>
{''.join(pill_svg)}

{''.join(field)}
{''.join(legend)}
</svg>
"""


def render_toolkit_svg(data: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w = 840

    groups = []
    max_y = 88.0
    col_w = (w - 80) / len(TOOLBOX)
    for gi, (label, items) in enumerate(TOOLBOX):
        x0 = 40 + gi * col_w
        groups.append(f'<text x="{x0:.1f}" y="74" font-family="{FONT_ROUND}" font-size="12" font-weight="700" fill="{c["ink2"]}">{esc(label)}</text>')
        x, y = x0, 88.0
        for ii, item in enumerate(items):
            iw = len(item) * 7.6 + 24
            if x + iw > x0 + col_w - 10:
                x, y = x0, y + 32
            groups.append(
                f'<g class="in" style="animation-delay:{0.1 + gi * 0.08 + ii * 0.05:.2f}s">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{iw:.1f}" height="24" rx="12" fill="{PASTEL[(gi + ii) % len(PASTEL)]}" fill-opacity="{1 if mode == "light" else .9}"/>'
                f'<text x="{x + iw / 2:.1f}" y="{y + 16.2:.1f}" text-anchor="middle" font-family="{FONT_ROUND}" font-size="12" font-weight="700" fill="{FACE}">{esc(item)}</text></g>'
            )
            x += iw + 6
            max_y = max(max_y, y)

    # Language bar: soft segments with a mochi riding on the leading language
    langs = data.get("languages") or []
    total = sum(float(l["pct"]) for l in langs) or 100.0
    by = max_y + 48
    h = int(by + 52)
    bx, bw = 40.0, w - 80.0
    segs, labels = [], []
    x = bx
    for i, lang in enumerate(langs):
        sw = bw * float(lang["pct"]) / total
        segs.append(f'<rect x="{x:.1f}" y="{by}" width="{max(2.0, sw - 3):.1f}" height="8" rx="4" fill="{PASTEL[i % len(PASTEL)]}"/>')
        x += sw
    lx = bx
    for i, lang in enumerate(langs):
        name, pct = lang["name"], f'{float(lang["pct"]):.0f}%'
        labels.append(
            f'<circle cx="{lx + 4:.1f}" cy="{by + 25:.1f}" r="4" fill="{PASTEL[i % len(PASTEL)]}"/>'
            f'<text x="{lx + 13:.1f}" y="{by + 29:.1f}" font-family="{FONT_ROUND}" font-size="11" font-weight="700" fill="{c["ink2"]}">{esc(name)}'
            f'<tspan dx="4" font-weight="500" fill="{c["muted"]}">{pct}</tspan></text>'
        )
        lx += 13 + len(name) * 6.9 + 4 + len(pct) * 6.4 + 22
    first_w = bw * float(langs[0]["pct"]) / total if langs else 60
    rider = (
        f'<g transform="translate({bx + first_w * 0.55:.1f} {by + 1})"><g class="m">{mochi(18, "#FFD9E6", blink_delay=2.0)}</g></g>'
        if langs else ""
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Toolbox and language mix">
<style>
:root{{--sh:{c['shadow']}}}
{BASE_CSS}
</style>
<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['bg2']}"/><stop offset="1" stop-color="{c['bg1']}"/></linearGradient></defs>
<rect width="{w}" height="{h}" rx="28" fill="url(#bg)"/>
<g transform="translate(52 42)">{mochi(18, "#E3DCFF", blink_delay=0.8)}</g>
<text x="68" y="43" font-family="{FONT_ROUND}" font-size="16" font-weight="800" fill="{c['ink']}">工具箱</text>
<text x="{w - 40}" y="43" text-anchor="end" font-family="{FONT_SANS}" font-size="11" fill="{c['muted']}">{int(data.get('repoCount', 0))} repos · 语言占比按仓库等权</text>
{''.join(groups)}
{''.join(segs)}
{rider}
{''.join(labels)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the xunrua profile README SVGs")
    parser.add_argument("--user", default=os.environ.get("GITHUB_USER", DEFAULT_USER))
    parser.add_argument("--offline", action="store_true", help="Render from cached data/telemetry.json")
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not args.offline and token:
        print(f"Fetching GitHub data for @{args.user}...")
        data = fetch_github_telemetry(args.user, token)
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif DATA_FILE.exists():
        print(f"Loading cached data from {DATA_FILE}...")
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    else:
        print("Error: GITHUB_TOKEN not set and no cached data/telemetry.json found.", file=sys.stderr)
        return 1

    metrics = compute_metrics(data)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for stale in OUT_DIR.glob("*.svg"):
        stale.unlink()

    for mode in ("light", "dark"):
        outputs = {
            f"hero-{mode}.svg": render_hero_svg(data, metrics, mode),
            f"toolbox-{mode}.svg": render_toolkit_svg(data, mode),
        }
        for filename, svg in outputs.items():
            ET.fromstring(svg)
            (OUT_DIR / filename).write_text(svg, encoding="utf-8")

    print(f"Generated 4 SVGs in {OUT_DIR} | streak={metrics['streak']}d today={metrics['today']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
