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


def fetch_contributions() -> tuple[int, int, list[tuple[str, int]]]:
    """Return (past_year_total, all_time_total, last_30_days)."""
    q1 = f"""{{
      user(login: "{USERNAME}") {{
        contributionsCollection {{
          contributionYears
          contributionCalendar {{
            totalContributions
            weeks {{
              contributionDays {{ date contributionCount }}
            }}
          }}
        }}
      }}
    }}"""
    d1 = gh_graphql(q1)["data"]["user"]["contributionsCollection"]
    cal = d1["contributionCalendar"]
    total_year = int(cal["totalContributions"])
    days = [
        (d["date"], int(d["contributionCount"]))
        for w in cal["weeks"]
        for d in w["contributionDays"]
    ]
    years = d1.get("contributionYears") or []
    if years:
        parts = [
            f'y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") '
            f"{{ contributionCalendar {{ totalContributions }} }}"
            for y in years
        ]
        q2 = f'{{ user(login: "{USERNAME}") {{ ' + " ".join(parts) + " } }"
        d2 = gh_graphql(q2)["data"]["user"]
        total_all_time = sum(int(d2[f"y{y}"]["contributionCalendar"]["totalContributions"]) for y in years)
    else:
        total_all_time = total_year
    return total_year, total_all_time, days[-30:]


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


def format_axis_date(iso_date: str) -> str:
    try:
        return dt.date.fromisoformat(iso_date).strftime("%b %d").upper()
    except Exception:
        return iso_date[-5:]


def build_curve(days: list[tuple[str, int]]) -> tuple[str, str, tuple[float, float, int], list[tuple[float, str]]]:
    x0, x1 = 32.0, 816.0
    y_top, y_bot = 160.0, 288.0
    values = [v for _, v in days]
    max_v = max(values) if values and max(values) > 0 else 1

    pts = []
    n = max(len(days) - 1, 1)
    for i, (date_str, v) in enumerate(days):
        x = x0 + (i / n) * (x1 - x0)
        y = y_bot - (v / max_v) * (y_bot - y_top)
        pts.append((x, y, v, date_str))

    line_parts = [f"M {pts[0][0]:.1f},{pts[0][1]:.1f}"]
    for i in range(1, len(pts)):
        px, py, _, _ = pts[i - 1]
        cx, cy, _, _ = pts[i]
        mx = (px + cx) / 2.0
        line_parts.append(f"C {mx:.1f},{py:.1f} {mx:.1f},{cy:.1f} {cx:.1f},{cy:.1f}")
    line_d = " ".join(line_parts)
    area_d = f"{line_d} L {x1:.1f},{y_bot:.1f} L {x0:.1f},{y_bot:.1f} Z"

    peak_pt = max(pts, key=lambda t: t[2])

    tick_indices = [0, 7, 14, 21, len(pts) - 1]
    ticks = [(pts[i][0], format_axis_date(pts[i][3])) for i in tick_indices if i < len(pts)]

    return line_d, area_d, (peak_pt[0], peak_pt[1], peak_pt[2]), ticks


def render_svg(
    *,
    mode: str,
    total_year: int,
    total_all_time: int,
    days: list[tuple[str, int]],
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
    pill_bg = "#16241C" if dark else "#E6F4EC"
    pill_border = "#1F4430" if dark else "#B7E1C8"
    pill_txt = "#4ADE80" if dark else "#15803D"
    grid = "#FFFFFF" if dark else "#141413"
    grid_op = "0.055" if dark else "0.06"
    ink = "#F4F4F5" if dark else "#161513"
    sub = "#A5AAB5" if dark else "#56534C"
    muted = "#6E737D" if dark else "#848078"
    accent = "#F06435" if dark else "#D94A1E"
    teal = "#2DD4BF" if dark else "#0F766E"
    area_top = "0.28" if dark else "0.20"
    scan_col = "#FFFFFF" if dark else "#141413"
    scan_op = "0.22" if dark else "0.14"

    sum_30d = sum(v for _, v in days)
    line_d, area_d, (px, py, peak_v), ticks = build_curve(days)

    peak_lbl_x = min(max(px, 72.0), 776.0)
    peak_lbl_y = max(py - 12.0, 146.0)

    active_repo = html.escape(recent_repos[0])
    repos_str = html.escape(" · ".join(recent_repos))
    updated_str = cst_now.strftime("%H:%M CST")
    probe_dot = "#22C55E" if site_ok else "#EF4444"

    axis_lines = []
    axis_labels = []
    for idx, (tx, lbl) in enumerate(ticks):
        anchor = "start" if idx == 0 else ("end" if idx == len(ticks) - 1 else "middle")
        if 0 < idx < len(ticks) - 1:
            axis_lines.append(f'      <line x1="{tx:.1f}" y1="140" x2="{tx:.1f}" y2="288"/>')
        axis_labels.append(
            f'  <text x="{tx:.1f}" y="308" text-anchor="{anchor}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1" fill="{muted}">{lbl}</text>'
        )
    axis_lines_svg = "\n".join(axis_lines)
    axis_labels_svg = "\n".join(axis_labels)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="848" height="444" viewBox="0 0 848 444" role="img" aria-labelledby="t d">
  <title id="t">Yaoyu Han / YaoO — Live Telemetry</title>
  <desc id="d">Yaoyu Han (YaoO), Shanghai. Be water, my friend. {sum_30d} commits in the last 30 days, {total_year} past year, {total_all_time} all-time. Active: {active_repo}. Recent repos: {repos_str}. Shanghai {temp} {weather_label}, 040925.xyz {site_status} ({site_ms}).</desc>
  <defs>
    <linearGradient id="area-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{accent}" stop-opacity="{area_top}"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="plot-clip">
      <rect x="30" y="138" width="788" height="154"/>
    </clipPath>
    <style>
      @keyframes blinkDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes scanLine {{ 0% {{ transform: translateX(0); opacity: 0.9; }} 100% {{ transform: translateX(788px); opacity: 0.1; }} }}
      @keyframes drawLine {{ from {{ stroke-dashoffset: 100; }} to {{ stroke-dashoffset: 0; }} }}
      .led   {{ animation: blinkDot 2.2s ease-in-out infinite; }}
      .scan  {{ animation: scanLine 6.5s linear infinite; }}
      .trace {{ stroke-dasharray: 100; animation: drawLine 1.6s cubic-bezier(.2,.8,.2,1) backwards; }}
      .sig1  {{ stroke-dasharray: 100; animation: drawLine 0.65s ease-out 0.1s backwards; }}
      .sig2  {{ stroke-dasharray: 100; animation: drawLine 1.05s ease-out 0.55s backwards; }}
      .sig3  {{ stroke-dasharray: 100; animation: drawLine 0.55s ease-out 1.3s backwards; }}
      .sig4  {{ stroke-dasharray: 100; animation: drawLine 0.75s ease-out 1.65s backwards; }}
      .sig5  {{ stroke-dasharray: 100; animation: drawLine 0.85s ease-out 2.15s backwards; }}
    </style>
  </defs>

  <!-- Single unified expanded canvas -->
  <rect x="0.5" y="0.5" width="847" height="443" rx="14" fill="{bg}" stroke="{border}" stroke-width="1"/>

  <!-- Left: Variable-width fountain-pen calligraphic signature "Yaoyu Han" -->
  <g transform="translate(22, 16) scale(0.92)" fill="none" stroke="{ink}" stroke-linecap="round" stroke-linejoin="round">
    <!-- Y -->
    <path pathLength="100" class="sig1" stroke-width="1.2" d="M 12,26 C 17,12 23,10 24,20 M 24,36 C 32,34 42,20 50,8 M 30,66 C 24,74 16,74 18,64 C 20,54 36,44 52,38"/>
    <path pathLength="100" class="sig1" stroke-width="3.3" d="M 24,18 C 25,26 23,33 26,36 M 50,9 C 44,28 37,52 30,66"/>
    <!-- aoyu -->
    <path pathLength="100" class="sig2" stroke-width="1.2" d="M 66,38 C 58,34 50,40 52,48 C 54,54 62,50 68,38 M 70,51 C 76,52 82,42 87,39 C 93,36 96,44 90,50 C 84,54 80,46 86,40 M 96,46 C 102,44 106,38 109,38 M 111,51 C 116,50 122,42 125,38 M 114,68 C 108,76 100,74 103,65 C 106,56 122,46 134,38 M 136,51 C 142,50 148,42 151,38 M 153,51 C 160,52 168,46 176,41"/>
    <path pathLength="100" class="sig2" stroke-width="2.9" d="M 68,38 C 66,44 66,49 70,51 M 109,38 C 107,44 107,49 111,51 M 125,38 C 122,49 118,60 114,68 M 134,38 C 132,44 132,49 136,51 M 151,38 C 149,44 149,49 153,51"/>
    <!-- H -->
    <path pathLength="100" class="sig3" stroke-width="3.3" d="M 196,12 C 190,28 184,45 180,58 M 218,10 C 212,27 206,45 202,58"/>
    <path pathLength="100" class="sig3" stroke-width="1.3" d="M 178,38 C 194,33 212,30 228,31"/>
    <!-- an -->
    <path pathLength="100" class="sig4" stroke-width="1.2" d="M 244,38 C 236,34 228,40 230,48 C 232,54 240,50 246,38 M 248,51 C 254,51 259,43 263,38 M 261,51 C 266,42 273,37 278,38 M 280,50 C 288,53 302,46 318,41"/>
    <path pathLength="100" class="sig4" stroke-width="2.9" d="M 246,38 C 244,44 244,49 248,51 M 263,38 C 261,44 260,48 261,51 M 278,38 C 279,43 277,48 280,50"/>
  </g>

  <!-- Slash divider + smaller variable-width handwritten "YaoO" -->
  <line x1="326" y1="68" x2="340" y2="38" stroke="{muted}" stroke-opacity="0.55" stroke-width="1.3" stroke-linecap="round"/>
  <g transform="translate(346, 33) scale(0.56)" fill="none" stroke="{accent}" stroke-linecap="round" stroke-linejoin="round" opacity="0.94">
    <path pathLength="100" class="sig5" stroke-width="1.7" d="M 12,24 C 17,10 23,9 24,19 M 24,35 C 32,33 42,19 49,8 M 29,63 C 23,70 16,70 18,61 C 20,52 34,43 48,38 M 64,37 C 57,33 49,39 51,46 C 53,52 61,48 66,37 M 68,50 C 74,50 80,41 85,38 C 91,35 94,43 88,49 C 82,53 78,45 84,39 M 126,18 C 113,18 102,31 102,44 C 102,55 113,58 125,52 C 138,45 144,30 138,21 C 133,15 123,16 117,22"/>
    <path pathLength="100" class="sig5" stroke-width="3.8" d="M 24,18 C 25,25 23,32 26,35 M 49,9 C 43,27 36,50 29,63 M 66,37 C 64,43 64,48 68,50"/>
  </g>

  <!-- Motto with generous breathing room below signature -->
  <text x="34" y="114" font-family="Georgia,'Times New Roman',serif" font-style="italic" font-size="14" letter-spacing="0.4" fill="{sub}">Be water, my friend.</text>

  <!-- Right: LIVE pill + live site & weather telemetry -->
  <rect x="756" y="26" width="60" height="22" rx="11" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>
  <circle cx="770" cy="37" r="3.5" fill="#22C55E" class="led"/>
  <text x="779" y="41" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" font-weight="700" letter-spacing="1.2" fill="{pill_txt}">LIVE</text>

  <text x="816" y="82" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.6" fill="{ink}"><tspan fill="{probe_dot}">●</tspan> 040925.XYZ <tspan fill="{muted}">{html.escape(site_status)} · {html.escape(site_ms)}</tspan></text>
  <text x="816" y="110" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.6" fill="{muted}">SHANGHAI {html.escape(temp)} {html.escape(weather_label)} · 31.23°N 121.47°E</text>

  <line x1="32" y1="130" x2="816" y2="130" stroke="{border}" stroke-width="1"/>

  <!-- Full-width real 30-day commit waveform + timeline -->
  <g clip-path="url(#plot-clip)">
    <g stroke="{grid}" stroke-opacity="{grid_op}" stroke-width="1">
      <line x1="32" y1="164" x2="816" y2="164"/>
      <line x1="32" y1="205" x2="816" y2="205"/>
      <line x1="32" y1="246" x2="816" y2="246"/>
      <line x1="32" y1="288" x2="816" y2="288"/>
{axis_lines_svg}
    </g>

    <path d="{area_d}" fill="url(#area-grad)"/>
    <path d="{line_d}" pathLength="100" class="trace" fill="none" stroke="{accent}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="{px:.1f}" cy="{py:.1f}" r="4.2" fill="{bg}" stroke="{accent}" stroke-width="2.2"/>
    <text x="{peak_lbl_x:.1f}" y="{peak_lbl_y:.1f}" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" font-weight="600" letter-spacing="1" fill="{accent}">PEAK {peak_v}</text>
    <line class="scan" x1="32" y1="140" x2="32" y2="288" stroke="{scan_col}" stroke-opacity="{scan_op}" stroke-width="1"/>
  </g>

  <!-- Real 30-day date timeline -->
{axis_labels_svg}

  <line x1="32" y1="324" x2="816" y2="324" stroke="{border}" stroke-width="1"/>

  <!-- Bottom telemetry strip: 30D + Past Year + All Time + Recently Pushed/Active + Updated -->
  <text x="32" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="{muted}">30 DAYS</text>
  <text x="32" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="{ink}">{sum_30d}</text>

  <text x="128" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="{muted}">PAST YEAR</text>
  <text x="128" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="{ink}">{total_year}</text>

  <text x="236" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="{muted}">ALL TIME</text>
  <text x="236" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="{ink}">{total_all_time}</text>

  <text x="348" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="{muted}">RECENTLY PUSHED REPOS</text>
  <text x="348" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" font-weight="600" fill="{ink}">{repos_str}</text>
  <text x="348" y="389" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" font-weight="600" fill="{teal}">ACTIVE: {active_repo}</text>

  <text x="816" y="347" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="{muted}">UPDATED</text>
  <text x="816" y="370" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" fill="{sub}">{updated_str}</text>

  <!-- Minimal single-line personal footer: Games & TV -->
  <line x1="32" y1="406" x2="816" y2="406" stroke="{border}" stroke-width="1" stroke-dasharray="2 4"/>
  <text x="32" y="428" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" letter-spacing="0.4" fill="{muted}">OFF SCREEN  <tspan fill="{sub}">CS2 · LoL</tspan>  /  <tspan fill="{sub}">Peaky Blinders · Breaking Bad · Better Call Saul · Narcos · Prison Break</tspan></text>
</svg>
"""


def main() -> None:
    cst = dt.timezone(dt.timedelta(hours=8))
    now_cst = dt.datetime.now(cst)

    total_year, total_all_time, last_30d = fetch_contributions()
    recent_repos = fetch_recent_repos()
    temp, weather_label = fetch_shanghai_weather()
    site_status, site_ms, site_ok = probe_site()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for mode in ("light", "dark"):
        svg = render_svg(
            mode=mode,
            total_year=total_year,
            total_all_time=total_all_time,
            days=last_30d,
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
        f"Generated telemetry SVGs: {sum(v for _, v in last_30d)}/30d, {total_year}/yr, {total_all_time}/all-time, "
        f"repos {', '.join(recent_repos)}, Shanghai {temp} {weather_label}, site {site_status} ({site_ms})"
    )


if __name__ == "__main__":
    main()
