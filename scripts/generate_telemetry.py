#!/usr/bin/env python3
"""Generate unified GitHub profile SVGs (live telemetry + matching clickable work/link modules)."""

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

PROJECTS = [
    ("01", "work-01", "Ties", "Private archive of people: facts, timelines, instant search", "VUE · 2026", "#E85322"),
    ("02", "work-02", "Asset tracker", "What everything I own actually costs me per day", "TAURI 2 · 2026", "#E85322"),
    ("03", "work-03", "kasai-space", "Personal site & data index with a Git-backed admin panel", "ASTRO · 2025–", "#22C55E"),
    ("04", "work-04", "Campus resources", "Course material across roles, with a teaching assistant", "DJANGO · 2025", "#8C919B"),
]

LINKS = [
    ("link-site", "SITE", "040925.xyz", "Personal site & index", "#E85322"),
    ("link-ig", "INSTAGRAM", "@yaozenx", "Off screen · Shanghai", "#8C919B"),
]


def palette(mode: str) -> dict[str, str]:
    dark = mode == "dark"
    return {
        "bg": "#16181D" if dark else "#F5F4F0",
        "tile": "#13151A" if dark else "#FAF9F6",
        "border": "#2A2D35" if dark else "#D8D6CE",
        "ink": "#F4F4F5" if dark else "#141413",
        "sub": "#A1A6B0" if dark else "#4C4A44",
        "muted": "#7B808A" if dark else "#63615A",
        "label": "#717680" if dark else "#78756D",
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
            return f"{resp.status} OK" if ok else f"HTTP {resp.status}", f"{ms} ms", ok
    except Exception:
        return "OFFLINE", "-- ms", False


def build_curve(values: list[int], y_top: float, y_bot: float) -> tuple[str, str, str]:
    x0, x1 = 32.0, 546.0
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

    threshold = max(int(max_v * 0.65), 1)
    dots = []
    for x, y, v in pts:
        if v >= threshold:
            is_peak = v == max_v
            r = "3.8" if is_peak else "2.5"
            fill = "#FFFFFF" if is_peak else "#E85322"
            dots.append(
                f'      <circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{fill}" stroke="#E85322" stroke-width="1.6"/>'
            )
    return line_d, area_d, "\n".join(dots)


def render_telemetry_svg(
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
    p = palette(mode)
    sum_30d = sum(values)
    peak = max(values) if values else 0
    # Shifted down by 76px to house the integrated identity header
    line_d, area_d, dots_svg = build_curve(values, 170.0, 262.0)

    active_repo = html.escape(recent_repos[0])
    repos_line = html.escape(" · ".join(recent_repos))
    if len(repos_line) > 30:
        repos_line = repos_line[:29] + "…"

    synced_str = cst_now.strftime("%Y-%m-%d %H:%M CST")
    clock_str = cst_now.strftime("%H:%M CST")
    probe_dot = "#22C55E" if site_ok else "#EF4444"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="848" height="334" viewBox="0 0 848 334" role="img" aria-labelledby="t d">
  <title id="t">Yaoyu Han — Live Telemetry</title>
  <desc id="d">Yaoyu Han, Shanghai. Auto-generated telemetry: {sum_30d} commits in the last 30 days, {total_year} this year, Shanghai {temp} {weather_label}, 040925.xyz {site_status} in {site_ms}.</desc>
  <defs>
    <linearGradient id="area-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#E85322" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#E85322" stop-opacity="0.01"/>
    </linearGradient>
    <clipPath id="plot-clip">
      <rect x="28" y="160" width="522" height="106" rx="4"/>
    </clipPath>
    <style>
      @keyframes blinkDot {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.25; }} }}
      @keyframes scanLine {{ 0% {{ transform: translateX(0); opacity: 0.85; }} 100% {{ transform: translateX(522px); opacity: 0.15; }} }}
      @keyframes traceIn  {{ from {{ stroke-dashoffset: 900; }} to {{ stroke-dashoffset: 0; }} }}
      .led   {{ animation: blinkDot 2.2s ease-in-out infinite; }}
      .scan  {{ animation: scanLine 5.5s linear infinite; }}
      .trace {{ stroke-dasharray: 900; animation: traceIn 1.8s cubic-bezier(.2,.8,.2,1) backwards; }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="847" height="333" rx="12" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1"/>

  <!-- Top status bar -->
  <circle cx="24" cy="20" r="4" fill="#22C55E" class="led"/>
  <text x="38" y="24" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="1.6" fill="{p['muted']}">YAOZENO · LIVE TELEMETRY</text>
  <text x="826" y="24" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="1.2" fill="{p['muted']}">SYNCED {synced_str}</text>
  <line x1="0" y1="40" x2="848" y2="40" stroke="{p['border']}" stroke-width="1"/>

  <!-- Integrated identity strip -->
  <text x="22" y="84" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="30" font-weight="700" letter-spacing="-1" fill="{p['ink']}">Yaoyu Han</text>
  <rect x="186" y="66" width="1" height="22" fill="{p['border']}"/>
  <text x="204" y="75" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="13" fill="{p['sub']}">Small tools that keep my own data on my own machine.</text>
  <text x="204" y="95" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.8" fill="{p['label']}">CS · SHANGHAI MARITIME UNIV. '26  /  350 CITIES · 2021–2036 HOLIDAYS · 12 ZODIAC</text>
  <line x1="20" y1="114" x2="828" y2="114" stroke="{p['border']}" stroke-width="1"/>

  <!-- Left: 30-day commit waveform -->
  <rect x="20" y="132" width="538" height="182" rx="8" fill="#121316" stroke="#27292F" stroke-width="1"/>
  <text x="34" y="151" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" letter-spacing="1.5" fill="#8C919B">COMMIT ACTIVITY · LAST 30 DAYS</text>
  <text x="544" y="151" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" fill="#E85322">PEAK {peak} / DAY</text>

  <g clip-path="url(#plot-clip)">
    <g stroke="#FFFFFF" stroke-opacity="0.06" stroke-width="1">
      <line x1="28" y1="186" x2="550" y2="186"/>
      <line x1="28" y1="214" x2="550" y2="214"/>
      <line x1="28" y1="242" x2="550" y2="242"/>
      <line x1="158" y1="160" x2="158" y2="266"/>
      <line x1="289" y1="160" x2="289" y2="266"/>
      <line x1="420" y1="160" x2="420" y2="266"/>
    </g>
    <path d="{area_d}" fill="url(#area-grad)"/>
    <path d="{line_d}" class="trace" fill="none" stroke="#E85322" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <g>
{dots_svg}
    </g>
    <line class="scan" x1="28" y1="160" x2="28" y2="266" stroke="#FFFFFF" stroke-opacity="0.28" stroke-width="1"/>
  </g>

  <line x1="34" y1="278" x2="544" y2="278" stroke="#FFFFFF" stroke-opacity="0.08" stroke-width="1"/>
  <text x="34" y="299" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11.5" fill="#F4F4F5">{sum_30d} <tspan fill="#8C919B">COMMITS / 30D</tspan></text>
  <text x="236" y="299" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11.5" fill="#F4F4F5">{total_year} <tspan fill="#8C919B">CONTRIB / YR</tspan></text>
  <text x="544" y="299" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" fill="#2DD4BF">ACTIVE: {active_repo}</text>

  <!-- Right: 3 live sensor tiles -->
  <rect x="574" y="132" width="254" height="54" rx="8" fill="{p['tile']}" stroke="{p['border']}" stroke-width="1"/>
  <text x="588" y="151" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" letter-spacing="1.4" fill="{p['label']}">SHANGHAI · 31.23°N 121.47°E</text>
  <text x="588" y="174" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="16" font-weight="700" fill="{p['ink']}">{html.escape(temp)}</text>
  <text x="814" y="173" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" fill="{p['muted']}">{html.escape(weather_label)} · {clock_str}</text>

  <rect x="574" y="196" width="254" height="54" rx="8" fill="{p['tile']}" stroke="{p['border']}" stroke-width="1"/>
  <text x="588" y="215" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" letter-spacing="1.4" fill="{p['label']}">SITE PROBE · 040925.XYZ</text>
  <circle cx="593" cy="233" r="4" fill="{probe_dot}"/>
  <text x="605" y="238" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="15" font-weight="700" fill="{p['ink']}">{html.escape(site_status)}</text>
  <text x="814" y="237" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11.5" font-weight="600" fill="#E85322">{html.escape(site_ms)}</text>

  <rect x="574" y="260" width="254" height="54" rx="8" fill="{p['tile']}" stroke="{p['border']}" stroke-width="1"/>
  <text x="588" y="279" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" letter-spacing="1.4" fill="{p['label']}">RECENTLY PUSHED REPOS</text>
  <text x="588" y="301" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11.5" font-weight="600" fill="{p['ink']}">{repos_line}</text>
</svg>
"""


def render_work_row_svg(mode: str, num: str, title: str, desc: str, meta: str, dot: str) -> str:
    p = palette(mode)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="848" height="54" viewBox="0 0 848 54" role="img" aria-label="{html.escape(title)} — {html.escape(desc)}">
  <rect x="0.5" y="0.5" width="847" height="53" rx="10" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1"/>
  <circle cx="24" cy="27" r="3.5" fill="{dot}"/>
  <text x="40" y="31" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="1.2" fill="{p['label']}">{num}</text>
  <text x="74" y="32" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="15" font-weight="600" fill="{p['ink']}">{html.escape(title)}</text>
  <text x="234" y="31" font-family="ui-sans-serif,-apple-system,BlinkMacSystemFont,Helvetica,sans-serif" font-size="13" fill="{p['sub']}">{html.escape(desc)}</text>
  <text x="826" y="31" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="1" fill="{p['muted']}">{html.escape(meta)}  ↗</text>
</svg>
"""


def render_link_tile_svg(mode: str, tag: str, title: str, sub: str, accent: str) -> str:
    p = palette(mode)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="420" height="46" viewBox="0 0 420 46" role="img" aria-label="{html.escape(title)}">
  <rect x="0.5" y="0.5" width="419" height="45" rx="9" fill="{p['bg']}" stroke="{p['border']}" stroke-width="1"/>
  <circle cx="20" cy="23" r="3.2" fill="{accent}"/>
  <text x="34" y="27" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" letter-spacing="1.4" fill="{p['label']}">{html.escape(tag)}</text>
  <text x="122" y="27" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" font-weight="600" fill="{p['ink']}">{html.escape(title)}</text>
  <text x="400" y="27" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" fill="{p['muted']}">{html.escape(sub)} ↗</text>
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
        (ASSETS_DIR / f"telemetry-{mode}.svg").write_text(
            render_telemetry_svg(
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
            ),
            encoding="utf-8",
        )
        for num, slug, title, desc, meta, dot in PROJECTS:
            (ASSETS_DIR / f"{slug}-{mode}.svg").write_text(
                render_work_row_svg(mode, num, title, desc, meta, dot),
                encoding="utf-8",
            )
        for slug, tag, title, sub, accent in LINKS:
            (ASSETS_DIR / f"{slug}-{mode}.svg").write_text(
                render_link_tile_svg(mode, tag, title, sub, accent),
                encoding="utf-8",
            )

    print(
        f"Generated unified SVGs: {sum(last_30d)}/30d, {total_year}/yr, "
        f"Shanghai {temp} {weather_label}, site {site_status} ({site_ms})"
    )


if __name__ == "__main__":
    main()
