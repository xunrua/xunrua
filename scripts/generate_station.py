#!/usr/bin/env python3
"""
xunrua v1.0 — Code Weather Station SVG Generator

Fetches live GitHub telemetry via GraphQL API and renders Light & Dark mode
bespoke SVG cards for the GitHub profile README:
  1. assets/v1/weather-hero-{light,dark}.svg
  2. assets/v1/telemetry-tide-{light,dark}.svg
  3. assets/v1/instruments-stack-{light,dark}.svg

Zero external Python dependencies (uses stdlib only).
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

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#FAFBFD",
        "panel": "#F2F5F9",
        "panel_alt": "#EEF3F8",
        "border": "#E2E8F0",
        "hairline": "#E7EDF4",
        "ink": "#0F172A",
        "ink_2": "#475569",
        "muted": "#8B9BB0",
        "accent": "#0284C7",
        "accent_soft": "#E0F2FE",
        "teal": "#0D9488",
        "amber": "#D97706",
        "amber_soft": "#FEF3C7",
        "purple": "#7C3AED",
        "tide_top": "#0EA5E9",
        "tide_bot": "#0EA5E9",
        "tide_top_op": "0.22",
        "tide_bot_op": "0.01",
        "bar_bg": "#E6ECF3",
        "cloud_front": "#FFFFFF",
        "cloud_back": "#DCE7F3",
        "cloud_stroke": "#94A3B8",
        "dial_ring": "#CBD5E1",
        "dial_bg": "#F1F7FD",
        "pill_bg": "#E8F4FD",
        "pill_ink": "#0369A1",
        "status_ok": "#10B981",
        "dot_ring": "#FAFBFD",
    },
    "dark": {
        "bg": "#10151C",
        "panel": "#161D26",
        "panel_alt": "#1A222D",
        "border": "#232D3B",
        "hairline": "#1E2734",
        "ink": "#F1F5F9",
        "ink_2": "#94A3B8",
        "muted": "#64748B",
        "accent": "#38BDF8",
        "accent_soft": "#0F293A",
        "teal": "#2DD4BF",
        "amber": "#FBBF24",
        "amber_soft": "#2B2412",
        "purple": "#A78BFA",
        "tide_top": "#38BDF8",
        "tide_bot": "#38BDF8",
        "tide_top_op": "0.26",
        "tide_bot_op": "0.02",
        "bar_bg": "#1F2937",
        "cloud_front": "#1F2A38",
        "cloud_back": "#17212D",
        "cloud_stroke": "#475569",
        "dial_ring": "#293548",
        "dial_bg": "#131C27",
        "pill_bg": "#132A3A",
        "pill_ink": "#7DD3FC",
        "status_ok": "#34D399",
        "dot_ring": "#10151C",
    },
}

LANG_FALLBACK_COLORS: dict[str, str] = {
    "Vue": "#41B883",
    "TypeScript": "#3178C6",
    "JavaScript": "#EAB308",
    "Go": "#00ADD8",
    "Kotlin": "#A97BFF",
    "Rust": "#DEA584",
    "Python": "#3572A5",
    "SCSS": "#C6538C",
    "Shell": "#89E051",
    "Other": "#94A3B8",
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
FONT_MONO = "ui-monospace, 'SF Mono', 'JetBrains Mono', Menlo, Consolas, monospace"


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
            "User-Agent": "xunrua-weather-station/1.0",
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

    # Aggregate repository languages
    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"].get("color") or LANG_FALLBACK_COLORS.get(name, "#94A3B8")
            lang_sizes[name] = lang_sizes.get(name, 0) + int(edge["size"])
            lang_colors[name] = color

    total_bytes = sum(lang_sizes.values())
    ranked = sorted(lang_sizes.items(), key=lambda kv: -kv[1])
    languages: list[dict[str, Any]] = []
    if total_bytes > 0:
        top5 = ranked[:5]
        other_bytes = sum(sz for _, sz in ranked[5:])
        for name, sz in top5:
            languages.append(
                {
                    "name": name,
                    "pct": round(sz * 100.0 / total_bytes, 1),
                    "color": lang_colors.get(name, LANG_FALLBACK_COLORS.get(name, "#94A3B8")),
                }
            )
        if other_bytes > 0:
            other_pct = round(max(0.1, 100.0 - sum(l["pct"] for l in languages)), 1)
            languages.append({"name": "Other", "pct": other_pct, "color": "#94A3B8"})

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


def compute_metrics(data: dict[str, Any], override_weather: str | None = None) -> dict[str, Any]:
    days: list[dict[str, Any]] = data.get("days", [])
    last30 = days[-30:] if len(days) >= 30 else days
    last7 = days[-7:] if len(days) >= 7 else days

    # Current streak (allowing today to be 0 if user hasn't pushed yet today)
    streak = 0
    for idx, d in enumerate(reversed(days)):
        cnt = int(d["contributionCount"])
        if cnt > 0:
            streak += 1
        elif idx == 0:
            continue
        else:
            break

    best_streak = 0
    cur = 0
    for d in days:
        if int(d["contributionCount"]) > 0:
            cur += 1
            if cur > best_streak:
                best_streak = cur
        else:
            cur = 0

    total_7d = sum(int(d["contributionCount"]) for d in last7)
    total_30d = sum(int(d["contributionCount"]) for d in last30)
    active_30d = sum(1 for d in last30 if int(d["contributionCount"]) > 0)
    avg_7d = total_7d / max(1, len(last7))
    avg_30d = total_30d / max(1, len(last30))

    peak_day = max(last30, key=lambda d: int(d["contributionCount"])) if last30 else {"date": "", "contributionCount": 0}

    # Weekday averages across the year (Mon=1..Sat=6, Sun=0 in GitHub API)
    wd_totals = {i: 0 for i in range(7)}
    wd_counts = {i: 0 for i in range(7)}
    for d in days:
        wd = int(d["weekday"])
        wd_totals[wd] += int(d["contributionCount"])
        wd_counts[wd] += 1
    # Order Mon -> Sun
    order = [(1, "MON"), (2, "TUE"), (3, "WED"), (4, "THU"), (5, "FRI"), (6, "SAT"), (0, "SUN")]
    weekday_stats = []
    for wd_idx, label in order:
        avg = wd_totals[wd_idx] / max(1, wd_counts[wd_idx])
        weekday_stats.append({"label": label, "avg": avg, "total": wd_totals[wd_idx]})

    # Determine weather state
    if override_weather:
        state = override_weather
    elif total_7d == 0:
        state = "clear"
    elif total_7d <= 20:
        state = "breeze"
    elif total_7d <= 80:
        state = "current"
    elif total_7d <= 200:
        state = "shower"
    else:
        state = "voltage"

    weather_catalog = {
        "clear": {
            "cn": "晴空静风",
            "en": "Clear Calm",
            "note": "气流畅朗，静心蓄力与构思",
            "temp_base": 18,
        },
        "breeze": {
            "cn": "微风晴好",
            "en": "Gentle Breeze",
            "note": f"近 7 日提交 {total_7d} 次 · 轻盈迭代中",
            "temp_base": 21,
        },
        "current": {
            "cn": "晴云流转",
            "en": "Steady Current",
            "note": f"近 7 日提交 {total_7d} 次 · 节奏稳健推进",
            "temp_base": 24,
        },
        "shower": {
            "cn": "骤雨疾行",
            "en": "Code Shower",
            "note": f"近 7 日提交 {total_7d} 次 · 高频密集输出",
            "temp_base": 27,
        },
        "voltage": {
            "cn": "晴空高能",
            "en": "High Voltage",
            "note": f"近 7 日提交 {total_7d} 次 · 全速编译，气流强劲",
            "temp_base": 30,
        },
    }
    wmeta = weather_catalog.get(state, weather_catalog["breeze"])
    # Smooth intuitive code temperature (18°C to 34°C)
    temp_c = min(34, int(round(18 + min(16.0, math.log1p(avg_7d) * 3.2))))

    return {
        "last30": last30,
        "last7": last7,
        "streak": streak,
        "best_streak": best_streak,
        "total_7d": total_7d,
        "total_30d": total_30d,
        "active_30d": active_30d,
        "avg_7d": avg_7d,
        "avg_30d": avg_30d,
        "peak_day": peak_day,
        "weekday_stats": weekday_stats,
        "weather_state": state,
        "weather_cn": wmeta["cn"],
        "weather_en": wmeta["en"],
        "weather_note": wmeta["note"],
        "temp_c": temp_c,
    }


def render_weather_emblem(state: str, c: dict[str, str], cx: float, cy: float) -> str:
    """Clean, airy geometric meteorological emblem inside the compass dial."""
    # Compass ticks (12 radial ticks around r=66..71)
    ticks = []
    for i in range(24):
        ang = math.radians(i * 15)
        r1 = 63 if i % 6 == 0 else (65 if i % 2 == 0 else 66.5)
        r2 = 70
        x1 = cx + r1 * math.cos(ang)
        y1 = cy + r1 * math.sin(ang)
        x2 = cx + r2 * math.cos(ang)
        y2 = cy + r2 * math.sin(ang)
        sw = "1.4" if i % 6 == 0 else "0.9"
        op = "0.75" if i % 6 == 0 else "0.35"
        ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{c["dial_ring"]}" stroke-width="{sw}" stroke-opacity="{op}" stroke-linecap="round"/>'
        )
    dial_svg = f"""
    <circle cx="{cx}" cy="{cy}" r="72" fill="{c['dial_bg']}" stroke="{c['border']}" stroke-width="1"/>
    <circle cx="{cx}" cy="{cy}" r="57" fill="none" stroke="{c['dial_ring']}" stroke-width="0.8" stroke-dasharray="2.5 4.5" stroke-opacity="0.7"/>
    {''.join(ticks)}
    """

    if state == "clear":
        # Crisp minimalist sun + calm horizon wave
        rays = []
        for i in range(8):
            ang = math.radians(i * 45)
            x1 = cx + 24 * math.cos(ang)
            y1 = (cy - 4) + 24 * math.sin(ang)
            x2 = cx + 33 * math.cos(ang)
            y2 = (cy - 4) + 33 * math.sin(ang)
            rays.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="{c["amber"]}" stroke-width="2.2" stroke-linecap="round"/>'
            )
        icon = f"""
        <g class="sun-spin" style="transform-origin: {cx}px {cy-4}px;">
          {''.join(rays)}
        </g>
        <circle cx="{cx}" cy="{cy-4}" r="16" fill="{c['amber']}" fill-opacity="0.18" stroke="{c['amber']}" stroke-width="2.2"/>
        <path d="M {cx-24} {cy+24} Q {cx-12} {cy+19} {cx} {cy+24} T {cx+24} {cy+24}" fill="none" stroke="{c['accent']}" stroke-width="2" stroke-linecap="round"/>
        """
    elif state == "breeze":
        # Warm sun peeking behind airy geometric cloud + breeze lines
        icon = f"""
        <circle cx="{cx+16}" cy="{cy-16}" r="14" fill="{c['amber']}" fill-opacity="0.22" stroke="{c['amber']}" stroke-width="2"/>
        <g class="cloud-float">
          <path d="M {cx-28} {cy+10} H {cx+22} A 13 13 0 0 0 {cx+20} {cy-16} A 18 18 0 0 0 {cx-14} {cy-14} A 12 12 0 0 0 {cx-28} {cy+10} Z"
                fill="{c['cloud_front']}" stroke="{c['accent']}" stroke-width="2" stroke-linejoin="round"/>
        </g>
        <path d="M {cx-26} {cy+22} H {cx+8} A 4 4 0 0 0 {cx+8} {cy+14}" fill="none" stroke="{c['teal']}" stroke-width="1.8" stroke-linecap="round"/>
        <path d="M {cx-14} {cy+29} H {cx+24}" fill="none" stroke="{c['accent']}" stroke-width="1.8" stroke-linecap="round" stroke-opacity="0.7"/>
        """
    elif state == "current":
        # Sun arc + two layered floating clouds
        icon = f"""
        <circle cx="{cx+18}" cy="{cy-18}" r="13" fill="{c['amber']}" fill-opacity="0.22" stroke="{c['amber']}" stroke-width="2"/>
        <g class="cloud-float-slow">
          <path d="M {cx-6} {cy-2} H {cx+32} A 9 9 0 0 0 {cx+30} {cy-20} A 13 13 0 0 0 {cx+5} {cy-18} A 8 8 0 0 0 {cx-6} {cy-2} Z"
                fill="{c['cloud_back']}" stroke="{c['cloud_stroke']}" stroke-width="1.4" stroke-linejoin="round"/>
        </g>
        <g class="cloud-float">
          <path d="M {cx-32} {cy+18} H {cx+18} A 12 12 0 0 0 {cx+16} {cy-6} A 17 17 0 0 0 {cx-16} {cy-4} A 11 11 0 0 0 {cx-32} {cy+18} Z"
                fill="{c['cloud_front']}" stroke="{c['accent']}" stroke-width="2" stroke-linejoin="round"/>
        </g>
        """
    elif state == "shower":
        # Crisp geometric cloud + animated slanted fresh cyan rain ticks
        icon = f"""
        <g class="cloud-float">
          <path d="M {cx-30} {cy+4} H {cx+24} A 12 12 0 0 0 {cx+22} {cy-20} A 17 17 0 0 0 {cx-12} {cy-18} A 11 11 0 0 0 {cx-30} {cy+4} Z"
                fill="{c['cloud_front']}" stroke="{c['accent']}" stroke-width="2" stroke-linejoin="round"/>
        </g>
        <g class="rain-1">
          <line x1="{cx-16}" y1="{cy+14}" x2="{cx-21}" y2="{cy+27}" stroke="{c['accent']}" stroke-width="2.2" stroke-linecap="round"/>
          <line x1="{cx+8}" y1="{cy+14}" x2="{cx+3}" y2="{cy+27}" stroke="{c['accent']}" stroke-width="2.2" stroke-linecap="round"/>
        </g>
        <g class="rain-2">
          <line x1="{cx-4}" y1="{cy+16}" x2="{cx-9}" y2="{cy+31}" stroke="{c['teal']}" stroke-width="2.2" stroke-linecap="round"/>
          <line x1="{cx+20}" y1="{cy+16}" x2="{cx+15}" y2="{cy+29}" stroke="{c['teal']}" stroke-width="2.2" stroke-linecap="round"/>
        </g>
        """
    else:
        # "voltage": Airy sunlit sky cloud + crisp glowing geometric bolt + energy orbit
        icon = f"""
        <circle cx="{cx}" cy="{cy+2}" r="43" fill="none" stroke="{c['accent']}" stroke-width="1" stroke-opacity="0.22"/>
        <circle cx="{cx+23}" cy="{cy-22}" r="11" fill="{c['amber']}" fill-opacity="0.24" stroke="{c['amber']}" stroke-width="1.8"/>
        <g class="cloud-float">
          <path d="M {cx-30} {cy+2} H {cx+22} A 12 12 0 0 0 {cx+20} {cy-22} A 17 17 0 0 0 {cx-14} {cy-20} A 11 11 0 0 0 {cx-30} {cy+2} Z"
                fill="{c['cloud_front']}" stroke="{c['accent']}" stroke-width="2" stroke-linejoin="round"/>
        </g>
        <polygon points="{cx+1},{cy-4} {cx-11},{cy+14} {cx-2},{cy+14} {cx-7},{cy+32} {cx+10},{cy+10} {cx},{cy+10}"
                 fill="{c['amber']}" stroke="{c['amber']}" stroke-width="1.2" stroke-linejoin="round" class="bolt-glow"/>
        <line x1="{cx-22}" y1="{cy+14}" x2="{cx-26}" y2="{cy+23}" stroke="{c['accent']}" stroke-width="2" stroke-linecap="round" stroke-opacity="0.75"/>
        <line x1="{cx+19}" y1="{cy+14}" x2="{cx+15}" y2="{cy+23}" stroke="{c['teal']}" stroke-width="2" stroke-linecap="round" stroke-opacity="0.75"/>
        """

    return dial_svg + icon


def render_hero_svg(data: dict[str, Any], metrics: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w, h = 840, 276
    login = esc(data["login"])
    bio = esc(data.get("bio") or "Full-Stack Developer")
    observed = esc(data.get("observedAt", ""))

    emblem = render_weather_emblem(metrics["weather_state"], c, 114, 158)

    # 7-day micro-barometer capsules (x=218..486, y=200..248)
    last7 = metrics["last7"]
    max7 = max([int(d["contributionCount"]) for d in last7] + [1])
    wd_letters = {0: "S", 1: "M", 2: "T", 3: "W", 4: "T", 5: "F", 6: "S"}
    micro_bars = []
    bar_x0 = 218
    bar_step = 38
    bar_w = 18
    bar_max_h = 30
    bar_base_y = 232
    for i, d in enumerate(last7):
        cnt = int(d["contributionCount"])
        bh = max(6, round((cnt / max7) * bar_max_h)) if cnt > 0 else 3
        bx = bar_x0 + i * bar_step
        by = bar_base_y - bh
        is_today = i == len(last7) - 1
        is_peak = cnt == max7 and cnt > 0
        fill = c["amber"] if is_peak else (c["teal"] if is_today else c["accent"])
        op = "0.95" if (is_peak or is_today) else ("0.58" if cnt > 0 else "0.22")
        letter = wd_letters.get(int(d["weekday"]), "·")
        micro_bars.append(
            f'<rect x="{bx}" y="{bar_base_y - bar_max_h}" width="{bar_w}" height="{bar_max_h}" rx="4.5" fill="{c["bar_bg"]}" fill-opacity="0.65"/>'
            f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="4.5" fill="{fill}" fill-opacity="{op}"/>'
            f'<text x="{bx + bar_w/2:.1f}" y="{bar_base_y + 14}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{c["ink_2"] if is_today else c["muted"]}" font-weight="{"700" if is_today else "500"}">{letter}</text>'
        )

    # Right 2x2 Telemetry Tiles
    tiles = [
        (534, 66, "CODE TEMP", f'{metrics["temp_c"]}°C', f'7D AVG {metrics["avg_7d"]:.1f}/d', c["amber"]),
        (676, 66, "STREAK", f'{metrics["streak"]}d', f'BEST {metrics["best_streak"]}d · LIVE', c["teal"]),
        (534, 162, "30D OUTPUT", f'{metrics["total_30d"]:,}', f'PEAK {int(metrics["peak_day"]["contributionCount"])}/d', c["accent"]),
        (676, 162, "ANNUAL", f'{int(data["totalContributions"]):,}', f'{int(data["repoCount"])} REPOS', c["purple"]),
    ]
    tile_svgs = []
    for tx, ty, label, val, sub, dot_col in tiles:
        tile_svgs.append(
            f"""
            <rect x="{tx}" y="{ty}" width="136" height="84" rx="12" fill="{c['panel']}" stroke="{c['hairline']}" stroke-width="1"/>
            <circle cx="{tx+14}" cy="{ty+19}" r="3" fill="{dot_col}"/>
            <text x="{tx+23}" y="{ty+22.5}" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="0.8" fill="{c['muted']}">{esc(label)}</text>
            <text x="{tx+14}" y="{ty+53}" font-family="{FONT_MONO}" font-size="23" font-weight="700" fill="{c['ink']}">{esc(val)}</text>
            <text x="{tx+14}" y="{ty+72}" font-family="{FONT_MONO}" font-size="9.5" fill="{c['muted']}">{esc(sub)}</text>
            """
        )

    bio_pill_w = max(72, len(data.get("bio") or "dev") * 9 + 28)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="xunrua Code Weather Station">
  <defs>
    <linearGradient id="accentStrip" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{c['accent']}"/>
      <stop offset="55%" stop-color="{c['teal']}"/>
      <stop offset="100%" stop-color="{c['amber']}"/>
    </linearGradient>
  </defs>
  <style>
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.35; }}
    }}
    @keyframes floatCloud {{
      0%, 100% {{ transform: translateY(0px); }}
      50% {{ transform: translateY(-3px); }}
    }}
    @keyframes floatSlow {{
      0%, 100% {{ transform: translateX(0px); }}
      50% {{ transform: translateX(3px); }}
    }}
    @keyframes boltGlow {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.65; }}
    }}
    @keyframes rainDrop {{
      0% {{ transform: translate(0px, -2px); opacity: 0.3; }}
      50% {{ opacity: 1; }}
      100% {{ transform: translate(-2px, 3px); opacity: 0.25; }}
    }}
    .live-dot {{ animation: pulseDot 2.8s ease-in-out infinite; }}
    .cloud-float {{ animation: floatCloud 4.5s ease-in-out infinite; }}
    .cloud-float-slow {{ animation: floatSlow 6s ease-in-out infinite; }}
    .bolt-glow {{ animation: boltGlow 2.4s ease-in-out infinite; }}
    .rain-1 {{ animation: rainDrop 1.8s ease-in-out infinite; }}
    .rain-2 {{ animation: rainDrop 1.8s ease-in-out 0.9s infinite; }}
  </style>

  <!-- Card frame -->
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="18" fill="{c['bg']}" stroke="{c['border']}" stroke-width="1"/>
  <!-- Subtle top spectrum hairline -->
  <rect x="28" y="0.5" width="96" height="2.2" rx="1.1" fill="url(#accentStrip)"/>

  <!-- Top telemetry bar -->
  <circle cx="34" cy="24" r="3.6" fill="{c['status_ok']}" class="live-dot"/>
  <text x="46" y="27.5" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.1" fill="{c['ink_2']}">STATION XR-01</text>
  <text x="145" y="27.5" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.8" fill="{c['muted']}">// CODE WEATHER OBSERVATORY</text>
  <text x="812" y="27.5" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="0.6" fill="{c['muted']}">OBSERVED {observed} · UTC+8 · v1.0</text>
  <line x1="28" y1="46" x2="812" y2="46" stroke="{c['hairline']}" stroke-width="1"/>

  <!-- Left weather compass dial -->
  {emblem}

  <!-- Center identity & weather readout -->
  <text x="218" y="102" font-family="{FONT_SANS}" font-size="33" font-weight="700" letter-spacing="-0.6" fill="{c['ink']}">{login}</text>
  <rect x="336" y="80" width="{bio_pill_w}" height="24" rx="12" fill="{c['pill_bg']}"/>
  <text x="{336 + bio_pill_w/2:.1f}" y="95.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" font-weight="600" fill="{c['pill_ink']}">{bio}</text>

  <text x="218" y="133" font-family="{FONT_SANS}" font-size="15.5" font-weight="600" fill="{c['accent']}">{esc(metrics['weather_cn'])} · {esc(metrics['weather_en'])}</text>
  <text x="218" y="156" font-family="{FONT_SANS}" font-size="12.5" fill="{c['ink_2']}">{esc(metrics['weather_note'])}</text>

  <text x="218" y="186" font-family="{FONT_MONO}" font-size="9.5" font-weight="600" letter-spacing="0.9" fill="{c['muted']}">LAST 7 DAYS BAROMETER</text>
  {''.join(micro_bars)}

  <!-- Vertical divider -->
  <line x1="514" y1="66" x2="514" y2="246" stroke="{c['hairline']}" stroke-width="1"/>

  <!-- Right 2x2 telemetry readout tiles -->
  {''.join(tile_svgs)}
</svg>
"""


def monotonic_cubic_path(points: list[tuple[float, float]]) -> str:
    """Fritsch-Carlson monotonic cubic Hermite interpolation to prevent undershoot below baseline."""
    n = len(points)
    if n == 0:
        return ""
    if n == 1:
        return f"M {points[0][0]:.2f} {points[0][1]:.2f}"
    if n == 2:
        return f"M {points[0][0]:.2f} {points[0][1]:.2f} L {points[1][0]:.2f} {points[1][1]:.2f}"

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    dx = [xs[i + 1] - xs[i] for i in range(n - 1)]
    dy = [ys[i + 1] - ys[i] for i in range(n - 1)]
    m = [dy[i] / dx[i] if dx[i] != 0 else 0.0 for i in range(n - 1)]

    tangents = [0.0] * n
    tangents[0] = m[0]
    tangents[-1] = m[-1]
    for i in range(1, n - 1):
        if m[i - 1] * m[i] <= 0:
            tangents[i] = 0.0
        else:
            tangents[i] = (m[i - 1] + m[i]) / 2.0

    for i in range(n - 1):
        if m[i] == 0:
            tangents[i] = 0.0
            tangents[i + 1] = 0.0
        else:
            a = tangents[i] / m[i]
            b = tangents[i + 1] / m[i]
            s = a * a + b * b
            if s > 9.0:
                t = 3.0 / math.sqrt(s)
                tangents[i] = t * a * m[i]
                tangents[i + 1] = t * b * m[i]

    cmds = [f"M {xs[0]:.2f} {ys[0]:.2f}"]
    for i in range(n - 1):
        h = dx[i]
        c1x = xs[i] + h / 3.0
        c1y = ys[i] + tangents[i] * h / 3.0
        c2x = xs[i + 1] - h / 3.0
        c2y = ys[i + 1] - tangents[i + 1] * h / 3.0
        cmds.append(f"C {c1x:.2f} {c1y:.2f}, {c2x:.2f} {c2y:.2f}, {xs[i+1]:.2f} {ys[i+1]:.2f}")
    return " ".join(cmds)


def short_date(iso_str: str) -> str:
    if not iso_str or len(iso_str) < 10:
        return ""
    return iso_str[5:].replace("-", ".")


def render_tide_svg(data: dict[str, Any], metrics: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w, h = 840, 248
    last30 = metrics["last30"]
    counts = [int(d["contributionCount"]) for d in last30]
    max_val = max(counts) if counts else 0
    # Nice rounded ceiling for y-axis
    if max_val <= 10:
        y_ceil = max(4, math.ceil(max_val / 2) * 2)
    elif max_val <= 50:
        y_ceil = math.ceil(max_val / 10) * 10
    else:
        y_ceil = math.ceil(max_val / 20) * 20

    plot_x0, plot_x1 = 56.0, 566.0
    plot_y0, plot_y1 = 84.0, 204.0
    plot_w = plot_x1 - plot_x0
    plot_h = plot_y1 - plot_y0

    n = len(counts)
    points: list[tuple[float, float]] = []
    for i, val in enumerate(counts):
        x = plot_x0 + (i / max(1, n - 1)) * plot_w
        y = plot_y1 - (val / max(1, y_ceil)) * plot_h
        points.append((x, y))

    line_d = monotonic_cubic_path(points)
    area_d = f"{line_d} L {points[-1][0]:.2f} {plot_y1:.2f} L {points[0][0]:.2f} {plot_y1:.2f} Z" if points else ""

    # Horizontal gridlines (0, 50%, 100%)
    grid_svgs = []
    for frac, label_val in [(0.0, 0), (0.5, y_ceil // 2), (1.0, y_ceil)]:
        gy = plot_y1 - frac * plot_h
        dash = "" if frac == 0.0 else 'stroke-dasharray="3 4"'
        grid_svgs.append(
            f'<line x1="{plot_x0}" y1="{gy:.1f}" x2="{plot_x1}" y2="{gy:.1f}" stroke="{c["hairline"]}" stroke-width="1" {dash}/>'
            f'<text x="{plot_x0 - 10}" y="{gy + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="{c["muted"]}">{label_val}</text>'
        )

    # X-axis date markers
    x_ticks = []
    if n >= 4:
        for idx in [0, n // 3, (2 * n) // 3, n - 1]:
            tx = points[idx][0]
            lbl = "TODAY" if idx == n - 1 else short_date(last30[idx]["date"])
            anchor = "start" if idx == 0 else ("end" if idx == n - 1 else "middle")
            x_ticks.append(
                f'<text x="{tx:.1f}" y="{plot_y1 + 19}" text-anchor="{anchor}" font-family="{FONT_MONO}" font-size="9.5" fill="{c["ink_2"] if idx == n-1 else c["muted"]}" font-weight="{"600" if idx == n-1 else "400"}">{esc(lbl)}</text>'
            )

    # Highlight peak point & today point
    peak_svg = ""
    if counts and max_val > 0:
        peak_idx = counts.index(max_val)
        px, py = points[peak_idx]
        # Clamp pill x inside plot bounds
        tag_text = f'PEAK {max_val} · {short_date(last30[peak_idx]["date"])}'
        tag_w = len(tag_text) * 6.2 + 16
        tag_x = max(plot_x0, min(plot_x1 - tag_w, px - tag_w / 2))
        tag_y = max(62.0, py - 26.0)
        peak_svg = f"""
        <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{plot_y1:.1f}" stroke="{c['accent']}" stroke-width="1" stroke-dasharray="2 3" stroke-opacity="0.5"/>
        <circle cx="{px:.1f}" cy="{py:.1f}" r="5" fill="{c['dot_ring']}" stroke="{c['amber']}" stroke-width="2.2"/>
        <rect x="{tag_x:.1f}" y="{tag_y:.1f}" width="{tag_w:.1f}" height="18" rx="6" fill="{c['amber_soft']}"/>
        <text x="{tag_x + tag_w/2:.1f}" y="{tag_y + 12.2:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.2" font-weight="700" fill="{c['amber']}">{esc(tag_text)}</text>
        """

    today_dot = ""
    if points:
        tx, ty = points[-1]
        today_dot = f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="4.2" fill="{c["dot_ring"]}" stroke="{c["teal"]}" stroke-width="2.2"/>'

    # Right Panel: Weekday Rhythm bars (x=604..812, y=88..214)
    wd_stats = metrics["weekday_stats"]
    max_wd = max([s["avg"] for s in wd_stats] + [1.0])
    wd_svgs = []
    wd_y0 = 96
    wd_step = 19.2
    bar_x = 640
    bar_max_w = 126
    for i, s in enumerate(wd_stats):
        ry = wd_y0 + i * wd_step
        bw = max(4.0, (s["avg"] / max_wd) * bar_max_w)
        is_top = s["avg"] == max_wd and s["avg"] > 0
        fill = c["teal"] if is_top else c["accent"]
        op = "0.95" if is_top else "0.52"
        wd_svgs.append(
            f'<text x="604" y="{ry + 7.5:.1f}" font-family="{FONT_MONO}" font-size="9.5" font-weight="{"700" if is_top else "500"}" fill="{c["ink"] if is_top else c["muted"]}">{s["label"]}</text>'
            f'<rect x="{bar_x}" y="{ry:.1f}" width="{bar_max_w}" height="8" rx="4" fill="{c["bar_bg"]}"/>'
            f'<rect x="{bar_x}" y="{ry:.1f}" width="{bw:.1f}" height="8" rx="4" fill="{fill}" fill-opacity="{op}"/>'
            f'<text x="812" y="{ry + 7.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" font-weight="{"700" if is_top else "500"}" fill="{c["ink_2"] if is_top else c["muted"]}">{s["avg"]:.1f}</text>'
        )

    summary_text = f'ACTIVE {metrics["active_30d"]}/30d  ·  AVG {metrics["avg_30d"]:.1f}/d'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="30-Day Commit Tide and Weekday Rhythm">
  <defs>
    <linearGradient id="tideGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{c['tide_top']}" stop-opacity="{c['tide_top_op']}"/>
      <stop offset="100%" stop-color="{c['tide_bot']}" stop-opacity="{c['tide_bot_op']}"/>
    </linearGradient>
    <linearGradient id="tideStroke" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{c['accent']}"/>
      <stop offset="100%" stop-color="{c['teal']}"/>
    </linearGradient>
  </defs>

  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="18" fill="{c['bg']}" stroke="{c['border']}" stroke-width="1"/>

  <!-- Section header -->
  <text x="28" y="29" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1.1" fill="{c['accent']}">01 // 30-DAY COMMIT TIDE</text>
  <text x="28" y="51" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{c['ink']}">三十日代码潮汐</text>
  <text x="566" y="49" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{c['muted']}">{esc(summary_text)}</text>

  <!-- Plot grid, area, curve -->
  {''.join(grid_svgs)}
  <path d="{area_d}" fill="url(#tideGrad)"/>
  <path d="{line_d}" fill="none" stroke="url(#tideStroke)" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"/>
  {peak_svg}
  {today_dot}
  {''.join(x_ticks)}

  <!-- Divider -->
  <line x1="586" y1="28" x2="586" y2="222" stroke="{c['hairline']}" stroke-width="1"/>

  <!-- Right panel: Weekday Rhythm -->
  <text x="604" y="29" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1.1" fill="{c['teal']}">WEEKDAY RHYTHM</text>
  <text x="604" y="51" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{c['ink']}">周节律均值</text>
  <text x="812" y="76" text-anchor="end" font-family="{FONT_MONO}" font-size="9.2" fill="{c['muted']}">COMMITS / DAY (1Y)</text>
  {''.join(wd_svgs)}
</svg>
"""


def render_instruments_svg(data: dict[str, Any], mode: str) -> str:
    c = THEMES[mode]
    w, h = 840, 206

    # 4 calm, structured instrument columns
    cols = [
        ("INTERFACE", c["accent"], "React · Next.js", "Vue · TypeScript · Tailwind"),
        ("ENGINE", c["teal"], "Go · Rust", "Node.js · Python · Kotlin"),
        ("STORAGE", c["purple"], "PostgreSQL · Redis", "MongoDB"),
        ("ORBIT", c["amber"], "Docker · Kubernetes", "GitHub Actions · AWS"),
    ]
    col_svgs = []
    col_w = 196
    x_start = 28
    for idx, (title, dot_col, line1, line2) in enumerate(cols):
        cx = x_start + idx * col_w
        if idx > 0:
            col_svgs.append(
                f'<line x1="{cx - 10}" y1="70" x2="{cx - 10}" y2="122" stroke="{c["hairline"]}" stroke-width="1"/>'
            )
        col_svgs.append(
            f"""
            <circle cx="{cx + 4}" cy="78" r="3.2" fill="{dot_col}"/>
            <text x="{cx + 14}" y="81.5" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1" fill="{c['muted']}">{esc(title)}</text>
            <text x="{cx}" y="102" font-family="{FONT_SANS}" font-size="13" font-weight="600" fill="{c['ink']}">{esc(line1)}</text>
            <text x="{cx}" y="121" font-family="{FONT_SANS}" font-size="12" fill="{c['ink_2']}">{esc(line2)}</text>
            """
        )

    # Live language spectrum bar
    langs = data.get("languages") or [
        {"name": "Vue", "pct": 30.8, "color": "#41B883"},
        {"name": "TypeScript", "pct": 30.5, "color": "#3178C6"},
        {"name": "JavaScript", "pct": 18.9, "color": "#EAB308"},
        {"name": "Go", "pct": 12.8, "color": "#00ADD8"},
        {"name": "Other", "pct": 7.0, "color": "#94A3B8"},
    ]
    bar_x0 = 28.0
    bar_total_w = 784.0
    bar_y = 152.0
    bar_h = 8.0
    gap = 3.0
    usable_w = bar_total_w - gap * max(0, len(langs) - 1)
    total_pct = sum(float(l["pct"]) for l in langs) or 100.0

    seg_svgs = []
    leg_svgs = []
    cur_x = bar_x0
    # Compute content-aware horizontal layout for evenly spaced legend items
    est_widths = [18.0 + (len(str(l["name"])) + len(f'{float(l["pct"]):.1f}%') + 1) * 6.5 for l in langs]
    total_leg_w = sum(est_widths)
    leg_gap = max(14.0, (bar_total_w - total_leg_w) / max(1, len(langs) - 1)) if len(langs) > 1 else 0.0
    leg_x = bar_x0
    for i, lang in enumerate(langs):
        pct = float(lang["pct"])
        seg_w = max(6.0, (pct / total_pct) * usable_w)
        # Prevent overflow on last segment
        if i == len(langs) - 1:
            seg_w = max(6.0, (bar_x0 + bar_total_w) - cur_x)
        color = lang.get("color") or LANG_FALLBACK_COLORS.get(lang["name"], "#94A3B8")
        seg_svgs.append(
            f'<rect x="{cur_x:.1f}" y="{bar_y:.1f}" width="{seg_w:.1f}" height="{bar_h:.1f}" rx="4" fill="{esc(color)}"/>'
        )
        cur_x += seg_w + gap

        leg_svgs.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="178" r="3.4" fill="{esc(color)}"/>'
            f'<text x="{leg_x + 13:.1f}" y="181.5" font-family="{FONT_MONO}" font-size="10.5" fill="{c["ink_2"]}">'
            f'<tspan font-weight="600" fill="{c["ink"]}">{esc(lang["name"])}</tspan> {pct:.1f}%</text>'
        )
        leg_x += est_widths[i] + leg_gap

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Observatory Instruments and Live Language Spectrum">
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="18" fill="{c['bg']}" stroke="{c['border']}" stroke-width="1"/>

  <text x="28" y="29" font-family="{FONT_MONO}" font-size="10" font-weight="700" letter-spacing="1.1" fill="{c['accent']}">02 // OBSERVATORY INSTRUMENTS</text>
  <text x="28" y="51" font-family="{FONT_SANS}" font-size="15.5" font-weight="700" fill="{c['ink']}">技术栈与语言光谱</text>
  <text x="812" y="49" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{c['muted']}">LIVE REPO SPECTRUM</text>

  {''.join(col_svgs)}

  <line x1="28" y1="138" x2="812" y2="138" stroke="{c['hairline']}" stroke-width="1"/>
  {''.join(seg_svgs)}
  {''.join(leg_svgs)}
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate xunrua Code Weather Station SVGs")
    parser.add_argument("--user", default=os.environ.get("GITHUB_USER", DEFAULT_USER))
    parser.add_argument("--offline", action="store_true", help="Render from cached data/telemetry.json")
    parser.add_argument("--demo-weather", choices=["clear", "breeze", "current", "shower", "voltage"], default=None)
    args = parser.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    data: dict[str, Any]

    if not args.offline and token:
        print(f"Fetching live GitHub telemetry for @{args.user}...")
        data = fetch_github_telemetry(args.user, token)
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    elif DATA_FILE.exists():
        print(f"Loading cached telemetry from {DATA_FILE}...")
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    else:
        print("Error: GITHUB_TOKEN not set and no cached data/telemetry.json found.", file=sys.stderr)
        return 1

    metrics = compute_metrics(data, override_weather=args.demo_weather)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for mode in ("light", "dark"):
        outputs = {
            f"weather-hero-{mode}.svg": render_hero_svg(data, metrics, mode),
            f"telemetry-tide-{mode}.svg": render_tide_svg(data, metrics, mode),
            f"instruments-stack-{mode}.svg": render_instruments_svg(data, mode),
        }
        for filename, svg_str in outputs.items():
            ET.fromstring(svg_str)
            (OUT_DIR / filename).write_text(svg_str, encoding="utf-8")

    print(
        f"Generated 6 SVGs in {OUT_DIR} | weather={metrics['weather_state']} "
        f"temp={metrics['temp_c']}C streak={metrics['streak']}d 30d={metrics['total_30d']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
