#!/usr/bin/env python3
"""Generate a single unified live-telemetry GitHub profile SVG (light & dark)."""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

USERNAME = "YaoZenO"
SITE_URL = "https://www.040925.xyz/"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

WMO_LABELS = {
    0: "CLEAR",
    1: "MAINLY CLEAR",
    2: "PARTLY CLOUDY",
    3: "OVERCAST",
    45: "FOG",
    48: "RIME FOG",
    51: "DRIZZLE",
    53: "DRIZZLE",
    55: "DRIZZLE",
    61: "LIGHT RAIN",
    63: "RAIN",
    65: "HEAVY RAIN",
    71: "LIGHT SNOW",
    73: "SNOW",
    75: "HEAVY SNOW",
    80: "SHOWERS",
    81: "SHOWERS",
    82: "HEAVY SHOWERS",
    95: "THUNDERSTORM",
}


def gh_graphql(query: str) -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        body = json.dumps({"query": query}).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": f"{USERNAME}-profile-telemetry",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    out = subprocess.check_output(["gh", "api", "graphql", "-f", f"query={query}"])
    return json.loads(out.decode("utf-8"))


def gh_rest(path: str) -> list | dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-telemetry",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(f"https://api.github.com/{path}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    out = subprocess.check_output(["gh", "api", path])
    return json.loads(out.decode("utf-8"))


def fetch_contributions() -> tuple[int, list[int]]:
    query = f"""{{
      user(login: "{USERNAME}") {{
        contributionsCollection {{
          contributionCalendar {{
            totalContributions
            weeks {{
              contributionDays {{ date contributionCount }}
            }}
          }}
        }}
      }}
    }}"""
    data = gh_graphql(query)
    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [d["contributionCount"] for w in cal["weeks"] for d in w["contributionDays"]]
    return int(cal["totalContributions"]), days[-30:]


def fetch_recent_repos() -> list[str]:
    repos = gh_rest(f"users/{USERNAME}/repos?sort=pushed&per_page=12")
    names = [
        r["name"]
        for r in repos
        if not r.get("fork") and r.get("name") != USERNAME
    ]
    return names[:3] or [USERNAME]


def fetch_shanghai_weather() -> tuple[str, str]:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=31.23&longitude=121.47"
        "&current=temperature_2m,weather_code&timezone=Asia/Shanghai"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": f"{USERNAME}-profile-telemetry"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            cur = json.loads(resp.read().decode("utf-8"))["current"]
        temp = f"{cur['temperature_2m']:.1f}°C"
        label = WMO_LABELS.get(int(cur.get("weather_code", 0)), "CLOUDY")
        return temp, label
    except Exception:
        return "--.-°C", "UNAVAILABLE"


def probe_site() -> tuple[str, str, bool]:
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(
            SITE_URL,
            method="HEAD",
            headers={"User-Agent": f"{USERNAME}-profile-telemetry"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            ok = 200 <= resp.status < 400
            return f"{resp.status} OK" if ok else f"HTTP {resp.status}", f"{ms}ms", ok
    except Exception:
        return "OFFLINE", "--", False


def build_curve(values: list[int], dark: bool) -> tuple[str, str, str, tuple[float, float, int]]:
    x0, x1 = 32.0, 816.0
    y_top, y_bot = 114.0, 232.0
    max_v = max(values) if values and max(values) > 0 else 1

    pts = []
    n = max(len(values) - 1, 1)
    for i, v in enumerate(values):
        x = x0 + (i / n) * (x1 - x0)
        y = y_bot - (v / max_v) * (y_bot - y_top)
        pts.append((x, y, v))

    line_parts = [f"M {pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for i in range(1, len(pts)):
        px, py, _ = pts[i - 1]
        cx, cy, _ = pts[i]
        mx = (px + cx) / 2.0
        line_parts.append(f"C {mx:.1f},{py:.1f} {mx:.1f},{cy:.1f} {cx:.1f},{cy:.1f}")
    line_d = " ".join(line_parts)
    area_d = f"{line_d} L {x1:.1f},{y_bot:.1f} L {x0:.1f},{y_bot:.1f} Z"

    # Find first peak for callout
    peak_pt = max(pts, key=lambda t: t[2])
    threshold = max(int(max_v * 0.65), 1)
    peak_fill = "#0F1115" if dark else "#F7F6F2"
    dots = []
    for x, y, v in pts:
        if v >= threshold:
            is_peak = (x == peak_pt[0] and y == peak_pt[1])
            r = "4.2" if is_peak else "2.6"
            fill = peak_fill if is_peak else "#E85322"
            dots.append(
                f'      <circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#E85322" stroke-width="2"/>'
            )
    return line_d, area_d, "\n".join(dots), peak_pt


def render_svg(
    *,
    mode: str,
    total_year: int,
    values: list[int],
    recent_repos: list[str],
    temp: str,
    weather_label: str,
    site_status: str,
    site_ms: str,
    site_ok: bool,
    cst_now: dt.datetime,
) -> str:
    dark = mode == "dark"
    bg = "#0F1115" if dark else "#F7F6F2"
    border = "#23262E" if dark else "#E2DFD7"
    grid = "#FFFFFF" if dark else "#141413"
    grid_op = "0.055" if dark else "0.06"
    ink = "#F4F4F5" if dark else "#161513"
    sub = "#9EA3AE" if dark else "#5E5B54"
    muted = "#6E737D" if dark else "#848078"
    accent = "#F06435" if dark else "#D94A1E"
    area_top = "0.28" if dark else "0.20"
    scan_col = "#FFFFFF" if dark else "#141413"
    scan_op = "0.22" if dark else "0.14"

    sum_30d = sum(values)
    line_d, area_d, dots_svg, (px, py, peak_v) = build_curve(values, dark)

    # Keep peak label inside bounds
    peak_lbl_x = min(max(px, 72.0), 776.0)
    peak_lbl_y = max(py - 12.0, 106.0)

    repos_str = html.escape(" · ".join(recent_repos))
    synced_str = cst_now.strftime("%H:%M CST")
    probe_dot = "#22C55E" if site_ok else "#EF4444"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="848" height="316" viewBox="0 0 848 316" role="img" aria-labelledby="t d">
  <title id="t">Yaoyu Han — Live Telemetry</title>
  <desc id="d">Yaoyu Han, Shanghai. {sum_30d} commits in the last 30 days, {total_year} this year. Shanghai {temp} {weather_label}, 040925.xyz {site_status} ({site_ms}).</desc>
  <defs>
    <linearGradient id="area-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{accent}" stop-opacity="{area_top}"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="plot-clip">
      <rect x="30" y="96" width="788" height="140"/>
    </clipPath>
    <style>
      @keyframes blinkDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.28; }} }}
      @keyframes scanLine {{ 0% {{ transform: translateX(0); opacity: 0.9; }} 100% {{ transform: translateX(788px); opacity: 0.1; }} }}
      @keyframes traceIn  {{ from {{ stroke-dashoffset: 100; }} to {{ stroke-dashoffset: 0; }} }}
      .led   {{ animation: blinkDot 2.4s ease-in-out infinite; }}
      .scan  {{ animation: scanLine 6.5s linear infinite; }}
      .trace {{ stroke-dasharray: 100; animation: traceIn 1.6s cubic-bezier(.2,.8,.2,1) backwards; }}
    </style>
  </defs>

  <!-- Single unified borderless-feel canvas (zero nested boxes) -->
  <rect x="0.5" y="0.5" width="847" height="315" rx="14" fill="{bg}" stroke="{border}" stroke-width="1"/>

  <!-- Header: Identity left, live sensors right -->
  <text x="32" y="44" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="24" font-weight="700" letter-spacing="-0.8" fill="{ink}">Yaoyu Han</text>
  <text x="32" y="66" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="12.5" fill="{sub}">Local-first tools that keep my own data on my own machine.</text>

  <circle cx="526" cy="37" r="3.5" fill="{probe_dot}" class="led"/>
  <text x="537" y="41" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.8" fill="{ink}">040925.XYZ <tspan fill="{muted}">{html.escape(site_status)} · {html.escape(site_ms)}</tspan></text>
  <text x="816" y="65" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.8" fill="{muted}">SHANGHAI {html.escape(temp)} {html.escape(weather_label)} · 31.23°N 121.47°E</text>

  <line x1="32" y1="84" x2="816" y2="84" stroke="{border}" stroke-width="1"/>

  <!-- Full-width real 30-day commit waveform -->
  <g clip-path="url(#plot-clip)">
    <g stroke="{grid}" stroke-opacity="{grid_op}" stroke-width="1">
      <line x1="32" y1="120" x2="816" y2="120"/>
      <line x1="32" y1="158" x2="816" y2="158"/>
      <line x1="32" y1="196" x2="816" y2="196"/>
      <line x1="32" y1="232" x2="816" y2="232"/>
      <line x1="228" y1="98" x2="228" y2="232"/>
      <line x1="424" y1="98" x2="424" y2="232"/>
      <line x1="620" y1="98" x2="620" y2="232"/>
    </g>

    <path d="{area_d}" fill="url(#area-grad)"/>
    <path d="{line_d}" pathLength="100" class="trace" fill="none" stroke="{accent}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
    <g>
{dots_svg}
    </g>
    <text x="{peak_lbl_x:.1f}" y="{peak_lbl_y:.1f}" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" font-weight="600" letter-spacing="1" fill="{accent}">PEAK {peak_v}</text>
    <line class="scan" x1="32" y1="98" x2="32" y2="232" stroke="{scan_col}" stroke-opacity="{scan_op}" stroke-width="1"/>
  </g>

  <line x1="32" y1="252" x2="816" y2="252" stroke="{border}" stroke-width="1"/>

  <!-- Clean 4-column typographic telemetry footer (zero boxes) -->
  <text x="32" y="274" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.4" fill="{muted}">LAST 30 DAYS</text>
  <text x="32" y="295" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="{ink}">{sum_30d} <tspan font-size="11" font-weight="400" fill="{muted}">commits</tspan></text>

  <text x="196" y="274" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.4" fill="{muted}">PAST YEAR</text>
  <text x="196" y="295" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="{ink}">{total_year} <tspan font-size="11" font-weight="400" fill="{muted}">total</tspan></text>

  <text x="364" y="274" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.4" fill="{muted}">RECENTLY ACTIVE</text>
  <text x="364" y="295" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" font-weight="600" fill="{ink}">{repos_str}</text>

  <text x="816" y="274" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.4" fill="{muted}">ACTIONS SYNC</text>
  <text x="816" y="295" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12" fill="{sub}">{synced_str}</text>
</svg>
"""


def main() -> None:
    cst = dt.timezone(dt.timedelta(hours=8))
    now_cst = dt.datetime.now(cst)

    total_year, last_30d = fetch_contributions()
    recent_repos = fetch_recent_repos()
    temp, weather_label = fetch_shanghai_weather()
    site_status, site_ms, site_ok = probe_site()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("light", "dark"):
        svg = render_svg(
            mode=mode,
            total_year=total_year,
            values=last_30d,
            recent_repos=recent_repos,
            temp=temp,
            weather_label=weather_label,
            site_status=site_status,
            site_ms=site_ms,
            site_ok=site_ok,
            cst_now=now_cst,
        )
        (ASSETS_DIR / f"telemetry-{mode}.svg").write_text(svg, encoding="utf-8")

    print(
        f"Generated unified telemetry SVGs: {sum(last_30d)}/30d, {total_year}/yr, "
        f"Shanghai {temp} {weather_label}, site {site_status} ({site_ms})"
    )


if __name__ == "__main__":
    main()
