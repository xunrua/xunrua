#!/usr/bin/env python3
"""
xunrua profile README: "mochi garden" SVG generator

Fetches GitHub contribution + language data via GraphQL and renders light and
dark variants of one animated card, assets/v1/profile-{light,dark}.svg:
intro + mochi mascot, a 30-day commit line chart, and the toolbox.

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
        "ink": "#2A2545", "ink2": "#5E5778", "muted": "#8E88A6",
        "grid": "#E6DFEE", "shadow": "#E9DDF0",
        "pill": "#FFFFFF", "accent": "#F0609A",
        "spark": "#FFB3CF",
    },
    "dark": {
        "bg1": "#17162B", "bg2": "#1D1A35",
        "ink": "#F7F3FF", "ink2": "#CBC4E6", "muted": "#9089B2",
        "grid": "#332E52", "shadow": "#0F0E1F",
        "pill": "#2A2546", "accent": "#FF8DB8",
        "spark": "#FF9EC4",
    },
}

# Mid-tone colours for data marks (language bar, legend, pill dots):
# readable on both the light and dark card.
LANG_DOT = ["#FF8DB4", "#A894FF", "#5FBDEB", "#5DCB8E", "#F2BE45", "#C3A6F0"]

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
    ("数据", ["PostgreSQL", "Redis", "MongoDB"]),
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


def monotone_path(points: list[tuple[float, float]]) -> str:
    """Fritsch-Carlson monotone cubic: smooth, never dips below zero between points."""
    n = len(points)
    if n < 2:
        return f"M{points[0][0]:.1f} {points[0][1]:.1f}" if points else ""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    t = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            t[i] = t[i + 1] = 0.0
        else:
            a, b = t[i] / d[i], t[i + 1] / d[i]
            if a * a + b * b > 9:
                k = 3 / math.sqrt(a * a + b * b)
                t[i], t[i + 1] = k * a * d[i], k * b * d[i]
    out = [f"M{xs[0]:.1f} {ys[0]:.1f}"]
    for i in range(n - 1):
        h = (xs[i + 1] - xs[i]) / 3
        out.append(
            f"C{xs[i] + h:.1f} {ys[i] + t[i] * h:.1f} {xs[i + 1] - h:.1f} {ys[i + 1] - t[i + 1] * h:.1f} {xs[i + 1]:.1f} {ys[i + 1]:.1f}"
        )
    return " ".join(out)


def text_w(text: str, size: float) -> float:
    """Rough rendered width: CJK glyphs are ~1em, Latin ~0.56em at bold weights."""
    return sum(size if ord(ch) > 0x2E80 else size * 0.56 for ch in text)


def nice_ceil(v: float) -> int:
    if v <= 4:
        return 4
    mag = 10 ** int(math.log10(v))
    for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * mag >= v:
            return int(m * mag)
    return int(10 * mag)


def render_card_svg(data: dict[str, Any], metrics: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w = 840
    name = esc(data.get("login", "xunrua"))
    sub = " · ".join(p for p in [data.get("name", ""), data.get("bio", "")] if p)
    total = int(data.get("totalContributions", 0))

    # ---------------- intro (left) ----------------
    pills = [(f"{total:,}", "今年 commits"), (f"{metrics['streak']}", "天连续")]
    pill_svg, px = [], 44.0
    for i, (num, lab) in enumerate(pills):
        pw_ = 30 + text_w(num, 17) + 6 + text_w(lab, 13) + 18
        pill_svg.append(
            f'<g class="in" style="animation-delay:{0.35 + i * 0.12:.2f}s">'
            f'<rect x="{px:.1f}" y="196" width="{pw_:.1f}" height="36" rx="18" fill="{c["pill"]}"/>'
            f'<circle cx="{px + 18:.1f}" cy="214" r="4.5" fill="{LANG_DOT[i]}"/>'
            f'<text x="{px + 30:.1f}" y="220" font-family="{FONT_ROUND}" font-size="17" font-weight="800" fill="{c["ink"]}">{num}'
            f'<tspan dx="6" font-family="{FONT_SANS}" font-size="13" font-weight="600" fill="{c["ink2"]}">{esc(lab)}</tspan></text></g>'
        )
        px += pw_ + 10

    perch_x = 44 + 188 + 26
    mascot = (
        f'<g transform="translate({perch_x} 128)"><g class="m" style="animation-delay:.2s">'
        f'{mochi(34, "#FFD9E6", face="dot", leaf=True, blink_delay=1.0)}</g>'
        f'<g class="say"><path d="M6 -58 h42 a10 10 0 0 1 10 10 v4 a10 10 0 0 1 -10 10 h-30 l-8 7 l1 -7 h-5 a10 10 0 0 1 -10 -10 v-4 a10 10 0 0 1 10 -10z" fill="{c["pill"]}"/>'
        f'<text x="27" y="-41" text-anchor="middle" font-family="{FONT_ROUND}" font-size="13" font-weight="800" fill="{c["accent"]}">biu~</text></g></g>'
    )

    # ---------------- 30-day line chart (right) ----------------
    days = data["days"][-30:]
    vals = [int(d["contributionCount"]) for d in days]
    x0, x1, yt, yb = 470.0, 796.0, 70.0, 214.0
    top = nice_ceil(max(vals) if vals else 1)
    step = (x1 - x0) / max(1, len(vals) - 1)
    pts = [(x0 + i * step, yb - (v / top) * (yb - yt)) for i, v in enumerate(vals)]
    line = monotone_path(pts)
    area = f"{line} L{x1:.1f} {yb:.1f} L{x0:.1f} {yb:.1f}Z"

    grid = []
    for frac in (0, 0.5, 1):
        gy = yb - frac * (yb - yt)
        dash = "" if frac == 0 else ' stroke-dasharray="3 5"'
        grid.append(
            f'<line x1="{x0}" y1="{gy:.1f}" x2="{x1}" y2="{gy:.1f}" stroke="{c["grid"]}" stroke-width="1"{dash}/>'
            f'<text x="{x0 - 10}" y="{gy + 4:.1f}" text-anchor="end" font-family="{FONT_ROUND}" font-size="11.5" font-weight="600" fill="{c["muted"]}">{int(top * frac)}</text>'
        )

    def md(iso: str) -> str:
        d = dt.date.fromisoformat(iso)
        return f"{d.month}/{d.day}"

    today = vals[-1]
    xlabels = (
        f'<text x="{x0}" y="{yb + 22}" font-family="{FONT_ROUND}" font-size="11.5" font-weight="600" fill="{c["muted"]}">{md(days[0]["date"])}</text>'
        f'<text x="{(x0 + x1) / 2:.1f}" y="{yb + 22}" text-anchor="middle" font-family="{FONT_ROUND}" font-size="11.5" font-weight="600" fill="{c["muted"]}">{md(days[len(days) // 2]["date"])}</text>'
        f'<text x="{x1}" y="{yb + 22}" text-anchor="end" font-family="{FONT_ROUND}" font-size="12" font-weight="800" fill="{c["accent"]}">今天 +{today}</text>'
    )

    pk = max(range(len(vals)), key=lambda i: vals[i])
    pkx, pky = pts[pk]
    peak = (
        f'<g class="pop" style="animation-delay:1.5s"><circle cx="{pkx:.1f}" cy="{pky:.1f}" r="4.5" fill="{c["bg1"]}" stroke="{c["accent"]}" stroke-width="2.5"/>'
        f'<text x="{pkx:.1f}" y="{pky - 12:.1f}" text-anchor="middle" font-family="{FONT_ROUND}" font-size="12.5" font-weight="800" fill="{c["accent"]}">峰值 {vals[pk]}</text></g>'
    )

    tx, ty = pts[-1]
    today = vals[-1]
    rider = (
        f'<g class="pop" style="animation-delay:1.7s"><g transform="translate({tx:.1f} {ty + 2:.1f})"><g class="m" style="animation-delay:2s">'
        f'{mochi(24, "#FFC2D6", face="dot", leaf=True, blink_delay=0.6)}</g></g>'
        f'</g>'
    )

    avg = sum(vals) / max(1, len(vals))
    chart_head = (
        f'<text x="{x0 - 30}" y="40" font-family="{FONT_ROUND}" font-size="14" font-weight="800" fill="{c["ink"]}">近 30 天</text>'
        f'<text x="{x1}" y="40" text-anchor="end" font-family="{FONT_ROUND}" font-size="12.5" font-weight="600" fill="{c["ink2"]}">'
        f'共 {sum(vals):,} · 日均 {avg:.0f}</text>'
    )

    # ---------------- toolbox (bottom) ----------------
    ty0 = 288.0
    tool = [
        f'<line x1="44" y1="{ty0 - 20}" x2="{w - 44}" y2="{ty0 - 20}" stroke="{c["grid"]}" stroke-width="1.2" stroke-dasharray="2 6" stroke-linecap="round"/>',
        f'<g transform="translate(56 {ty0 + 12})">{mochi(18, "#E3DCFF", blink_delay=0.8)}</g>',
        f'<text x="72" y="{ty0 + 12}" font-family="{FONT_ROUND}" font-size="16" font-weight="800" fill="{c["ink"]}">工具箱</text>',
    ]
    col_w = (w - 88) / len(TOOLBOX)
    max_y = ty0 + 54
    for gi, (label, items) in enumerate(TOOLBOX):
        gx0 = 44 + gi * col_w
        tool.append(f'<text x="{gx0:.1f}" y="{ty0 + 44}" font-family="{FONT_ROUND}" font-size="13" font-weight="700" fill="{c["ink2"]}">{esc(label)}</text>')
        limit = col_w - 10
        rows: list[list[tuple[str, float]]] = []
        for item in sorted(items, key=lambda it: -text_w(it, 13)):
            iw = text_w(item, 13) + 26
            for row in rows:
                if sum(r[1] + 7 for r in row) + iw <= limit:
                    row.append((item, iw))
                    break
            else:
                rows.append([(item, iw)])
        placed = []
        for ri, row in enumerate(rows):
            x = gx0
            for item, iw in row:
                placed.append((item, iw, x, ty0 + 56 + ri * 34))
                x += iw + 7
        for ii, (item, iw, x, y) in enumerate(placed):
            tool.append(
                f'<g class="in" style="animation-delay:{0.2 + gi * 0.08 + ii * 0.05:.2f}s">'
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{iw:.1f}" height="27" rx="13.5" fill="{PASTEL[(gi + ii) % len(PASTEL)]}"/>'
                f'<text x="{x + iw / 2:.1f}" y="{y + 18.3:.1f}" text-anchor="middle" font-family="{FONT_ROUND}" font-size="13" font-weight="700" fill="{FACE}">{esc(item)}</text></g>'
            )
            max_y = max(max_y, y)

    langs = data.get("languages") or []
    ltot = sum(float(l["pct"]) for l in langs) or 100.0
    by = max_y + 58
    bx, bw = 44.0, w - 88.0
    x = bx
    for i, lang in enumerate(langs):
        sw = bw * float(lang["pct"]) / ltot
        tool.append(f'<rect class="grow" style="animation-delay:{0.4 + i * 0.08:.2f}s" x="{x:.1f}" y="{by}" width="{max(2.0, sw - 4):.1f}" height="10" rx="5" fill="{LANG_DOT[i % len(LANG_DOT)]}"/>')
        x += sw
    if langs:
        first_w = bw * float(langs[0]["pct"]) / ltot
        tool.append(f'<g transform="translate({bx + first_w * 0.5:.1f} {by + 1})"><g class="m">{mochi(18, "#FFD9E6", blink_delay=2.0)}</g></g>')
    lx = bx
    for i, lang in enumerate(langs):
        nm, pct = lang["name"], f'{float(lang["pct"]):.0f}%'
        tool.append(
            f'<circle cx="{lx + 5:.1f}" cy="{by + 30:.1f}" r="5" fill="{LANG_DOT[i % len(LANG_DOT)]}"/>'
            f'<text x="{lx + 16:.1f}" y="{by + 35:.1f}" font-family="{FONT_ROUND}" font-size="13" font-weight="700" fill="{c["ink"]}">{esc(nm)}'
            f'<tspan dx="5" font-weight="600" fill="{c["ink2"]}">{pct}</tspan></text>'
        )
        lx += 16 + text_w(nm, 13) + 5 + text_w(pct, 13) + 24
    h = int(by + 62)

    sparks = "".join(
        sparkle(x_, y_, s_, c["spark"], d_)
        for x_, y_, s_, d_ in [(330, 40, 0.7, 0), (812, 268, 0.5, 1.1), (360, 236, 0.5, 0.6), (24, 120, 0.5, 1.7)]
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{name}: profile, last 30 days of commits, and toolbox">
<style>
:root{{--sh:{c['shadow']}}}
{BASE_CSS}
.draw{{stroke-dasharray:1;stroke-dashoffset:1;animation:draw 1.8s .3s cubic-bezier(.4,0,.2,1) forwards}}
@keyframes draw{{to{{stroke-dashoffset:0}}}}
.fadein{{opacity:0;animation:fadein .8s 1.2s ease forwards}}
@keyframes fadein{{to{{opacity:1}}}}
.pop{{transform-box:fill-box;transform-origin:50% 100%;animation:pop .6s cubic-bezier(.2,1.5,.4,1) both}}
@keyframes pop{{from{{opacity:0;transform:scale(.3)}}to{{opacity:1;transform:none}}}}
.grow{{transform-box:fill-box;transform-origin:left center;animation:grow .9s cubic-bezier(.3,1.2,.5,1) both}}
@keyframes grow{{from{{transform:scaleX(0)}}to{{transform:none}}}}
</style>
<defs>
  <clipPath id="card"><rect width="{w}" height="{h}" rx="28"/></clipPath>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{c['bg1']}"/><stop offset="1" stop-color="{c['bg2']}"/></linearGradient>
  <linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{c['accent']}" stop-opacity="{'.28' if mode == 'light' else '.32'}"/><stop offset="1" stop-color="{c['accent']}" stop-opacity="0"/></linearGradient>
  <linearGradient id="stroke" x1="0" x2="1"><stop offset="0" stop-color="#B8A6FF"/><stop offset="1" stop-color="{c['accent']}"/></linearGradient>
  <radialGradient id="glowA" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFC6DA" stop-opacity="{'.55' if mode == 'light' else '.16'}"/><stop offset="1" stop-color="#FFC6DA" stop-opacity="0"/></radialGradient>
  <radialGradient id="glowB" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#C9D6FF" stop-opacity="{'.6' if mode == 'light' else '.18'}"/><stop offset="1" stop-color="#C9D6FF" stop-opacity="0"/></radialGradient>
</defs>
<rect width="{w}" height="{h}" rx="28" fill="url(#bg)"/>
<g clip-path="url(#card)"><circle cx="110" cy="50" r="190" fill="url(#glowA)"/><circle cx="780" cy="{h - 60}" r="240" fill="url(#glowB)"/></g>
{sparks}

<text class="in" x="46" y="72" font-family="{FONT_ROUND}" font-size="16" font-weight="700" fill="{c['ink2']}">hello, i'm</text>
<text class="in" style="animation-delay:.1s" x="44" y="128" font-family="{FONT_ROUND}" font-size="58" font-weight="800" letter-spacing="-1" textLength="188" lengthAdjust="spacingAndGlyphs" fill="{c['ink']}">{name}</text>
{mascot}
<text class="in" style="animation-delay:.2s" x="46" y="164" font-family="{FONT_SANS}" font-size="15" font-weight="500" fill="{c['ink2']}">{esc(sub)}</text>
{''.join(pill_svg)}

{chart_head}
{''.join(grid)}
<path class="fadein" d="{area}" fill="url(#area)"/>
<path class="draw" pathLength="1" d="{line}" fill="none" stroke="url(#stroke)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
{xlabels}
{peak}
{rider}

{''.join(tool)}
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
        outputs = {f"profile-{mode}.svg": render_card_svg(data, metrics, mode)}
        for filename, svg in outputs.items():
            ET.fromstring(svg)
            (OUT_DIR / filename).write_text(svg, encoding="utf-8")

    print(f"Generated 2 SVGs in {OUT_DIR} | streak={metrics['streak']}d today={metrics['today']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
