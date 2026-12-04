const USERNAME = "YaoZenO";
const SITE_URL = "https://www.040925.xyz/";

const WMO_LABELS = {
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
};

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

function escapeXml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#x27;");
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 8000) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

async function ghGraphql(query, token) {
  const res = await fetchWithTimeout("https://api.github.com/graphql", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      "User-Agent": `${USERNAME}-profile-telemetry`,
    },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) throw new Error(`GraphQL HTTP ${res.status}`);
  return res.json();
}

async function fetchContributions(token) {
  if (!token) return { totalYear: 0, totalAllTime: 0, days: fallbackDays() };
  try {
    const q1 = `{
      user(login: "${USERNAME}") {
        contributionsCollection {
          contributionYears
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays { date contributionCount }
            }
          }
        }
      }
    }`;
    const d1 = (await ghGraphql(q1, token))?.data?.user?.contributionsCollection;
    if (!d1) return { totalYear: 0, totalAllTime: 0, days: fallbackDays() };

    const cal = d1.contributionCalendar;
    const totalYear = Number(cal.totalContributions) || 0;
    const allDays = cal.weeks.flatMap((w) =>
      w.contributionDays.map((d) => [d.date, Number(d.contributionCount) || 0])
    );
    const days = allDays.slice(-30);

    const years = d1.contributionYears || [];
    let totalAllTime = totalYear;
    if (years.length > 0) {
      const parts = years.map(
        (y) =>
          `y${y}: contributionsCollection(from: "${y}-01-01T00:00:00Z", to: "${y}-12-31T23:59:59Z") { contributionCalendar { totalContributions } }`
      );
      const q2 = `{ user(login: "${USERNAME}") { ${parts.join(" ")} } }`;
      const d2 = (await ghGraphql(q2, token))?.data?.user;
      if (d2) {
        totalAllTime = years.reduce(
          (sum, y) => sum + (Number(d2[`y${y}`]?.contributionCalendar?.totalContributions) || 0),
          0
        );
      }
    }
    return { totalYear, totalAllTime, days: days.length ? days : fallbackDays() };
  } catch {
    return { totalYear: 0, totalAllTime: 0, days: fallbackDays() };
  }
}

function fallbackDays() {
  const now = new Date();
  const out = [];
  for (let i = 29; i >= 0; i--) {
    const d = new Date(now.getTime() - i * 86400000);
    out.push([d.toISOString().slice(0, 10), 0]);
  }
  return out;
}

async function fetchRecentRepos(token) {
  try {
    const headers = {
      Accept: "application/vnd.github+json",
      "User-Agent": `${USERNAME}-profile-telemetry`,
    };
    if (token) headers.Authorization = `Bearer ${token}`;
    const res = await fetchWithTimeout(
      `https://api.github.com/users/${USERNAME}/repos?sort=pushed&per_page=12`,
      { headers }
    );
    if (!res.ok) return [USERNAME];
    const repos = await res.json();
    const names = repos
      .filter((r) => !r.fork && r.name !== USERNAME)
      .map((r) => r.name)
      .slice(0, 3);
    return names.length ? names : [USERNAME];
  } catch {
    return [USERNAME];
  }
}

async function fetchShanghaiWeather() {
  const url =
    "https://api.open-meteo.com/v1/forecast?latitude=31.23&longitude=121.47&current=temperature_2m,weather_code&timezone=Asia/Shanghai";
  try {
    const res = await fetchWithTimeout(url, {
      headers: { "User-Agent": `${USERNAME}-profile-telemetry` },
    });
    if (!res.ok) return { temp: "--.-°C", label: "UNAVAILABLE" };
    const data = await res.json();
    const cur = data.current;
    const temp = `${Number(cur.temperature_2m).toFixed(1)}°C`;
    const label = WMO_LABELS[Number(cur.weather_code)] ?? "CLOUDY";
    return { temp, label };
  } catch {
    return { temp: "--.-°C", label: "UNAVAILABLE" };
  }
}

async function probeSite() {
  const t0 = Date.now();
  try {
    const res = await fetchWithTimeout(SITE_URL, {
      method: "HEAD",
      headers: { "User-Agent": `${USERNAME}-profile-telemetry` },
    });
    const ms = Date.now() - t0;
    const ok = res.status >= 200 && res.status < 400;
    return {
      status: ok ? `${res.status} OK` : `HTTP ${res.status}`,
      ms: `${ms}ms`,
      ok,
    };
  } catch {
    return { status: "OFFLINE", ms: "--", ok: false };
  }
}

function formatAxisDate(isoDate) {
  const parts = String(isoDate).split("-");
  if (parts.length !== 3) return String(isoDate).slice(-5);
  const m = Number(parts[1]) - 1;
  const day = parts[2].padStart(2, "0");
  return `${MONTHS[m] || parts[1]} ${day}`;
}

function formatCstTimestamp(date) {
  const cst = new Date(date.getTime() + 8 * 3600 * 1000);
  const mm = String(cst.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(cst.getUTCDate()).padStart(2, "0");
  const hh = String(cst.getUTCHours()).padStart(2, "0");
  const mi = String(cst.getUTCMinutes()).padStart(2, "0");
  return `${mm}-${dd} ${hh}:${mi} CST`;
}

function buildCurve(days) {
  const x0 = 32.0;
  const x1 = 816.0;
  const yTop = 160.0;
  const yBot = 288.0;
  const maxV = Math.max(...days.map(([, v]) => v), 1);
  const n = Math.max(days.length - 1, 1);

  const pts = days.map(([dateStr, v], i) => {
    const x = x0 + (i / n) * (x1 - x0);
    const y = yBot - (v / maxV) * (yBot - yTop);
    return { x, y, v, dateStr };
  });

  const parts = [`M ${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`];
  for (let i = 1; i < pts.length; i++) {
    const p = pts[i - 1];
    const c = pts[i];
    const mx = (p.x + c.x) / 2.0;
    parts.push(`C ${mx.toFixed(1)},${p.y.toFixed(1)} ${mx.toFixed(1)},${c.y.toFixed(1)} ${c.x.toFixed(1)},${c.y.toFixed(1)}`);
  }
  const lineD = parts.join(" ");
  const areaD = `${lineD} L ${x1.toFixed(1)},${yBot.toFixed(1)} L ${x0.toFixed(1)},${yBot.toFixed(1)} Z`;

  let peak = pts[0];
  for (const pt of pts) {
    if (pt.v > peak.v) peak = pt;
  }

  const tickIndices = [0, 7, 14, 21, pts.length - 1];
  const ticks = tickIndices
    .filter((idx) => idx >= 0 && idx < pts.length)
    .map((idx) => [pts[idx].x, formatAxisDate(pts[idx].dateStr)]);

  return { lineD, areaD, peak, ticks };
}

function renderSvg({ mode, totalYear, totalAllTime, days, recentRepos, weather, site, now }) {
  const dark = mode === "dark";
  const bg = dark ? "#0F1115" : "#F7F6F2";
  const border = dark ? "#23262E" : "#E2DFD7";
  const pillBg = dark ? "#16241C" : "#E6F4EC";
  const pillBorder = dark ? "#1F4430" : "#B7E1C8";
  const pillTxt = dark ? "#4ADE80" : "#15803D";
  const grid = dark ? "#FFFFFF" : "#141413";
  const gridOp = dark ? "0.055" : "0.06";
  const ink = dark ? "#F4F4F5" : "#161513";
  const sub = dark ? "#A5AAB5" : "#56534C";
  const muted = dark ? "#6E737D" : "#848078";
  const accent = dark ? "#F06435" : "#D94A1E";
  const teal = dark ? "#2DD4BF" : "#0F766E";
  const areaTop = dark ? "0.28" : "0.20";
  const scanCol = dark ? "#FFFFFF" : "#141413";
  const scanOp = dark ? "0.22" : "0.14";

  const sum30d = days.reduce((s, [, v]) => s + v, 0);
  const { lineD, areaD, peak, ticks } = buildCurve(days);
  const peakLblX = Math.min(Math.max(peak.x, 72.0), 776.0);
  const peakLblY = Math.max(peak.y - 12.0, 146.0);

  const activeRepo = escapeXml(recentRepos[0]);
  const reposStr = escapeXml(recentRepos.join(" · "));
  const updatedStr = formatCstTimestamp(now);
  const probeDot = site.ok ? "#22C55E" : "#EF4444";

  const axisLines = [];
  const axisLabels = [];
  ticks.forEach(([tx, lbl], idx) => {
    const anchor = idx === 0 ? "start" : idx === ticks.length - 1 ? "end" : "middle";
    if (idx > 0 && idx < ticks.length - 1) {
      axisLines.push(`      <line x1="${tx.toFixed(1)}" y1="140" x2="${tx.toFixed(1)}" y2="288"/>`);
    }
    axisLabels.push(
      `  <text x="${tx.toFixed(1)}" y="308" text-anchor="${anchor}" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1" fill="${muted}">${lbl}</text>`
    );
  });

  return `<svg xmlns="http://www.w3.org/2000/svg" width="848" height="444" viewBox="0 0 848 444" role="img" aria-labelledby="t d">
  <title id="t">Yaoyu Han / YaoO — Live Telemetry</title>
  <desc id="d">Yaoyu Han (YaoO), Shanghai. Be water, my friend. ${sum30d} commits in the last 30 days, ${totalYear} past year, ${totalAllTime} all-time. Active: ${activeRepo}. Recent repos: ${reposStr}. Shanghai ${escapeXml(weather.temp)} ${escapeXml(weather.label)}, 040925.xyz ${escapeXml(site.status)} (${escapeXml(site.ms)}).</desc>
  <defs>
    <linearGradient id="area-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="${accent}" stop-opacity="${areaTop}"/>
      <stop offset="100%" stop-color="${accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="plot-clip">
      <rect x="30" y="138" width="788" height="154"/>
    </clipPath>
    <style>
      @keyframes blinkDot { 0%, 100% { opacity: 1; } 50% { opacity: 0.25; } }
      @keyframes scanLine { 0% { transform: translateX(0); opacity: 0.9; } 100% { transform: translateX(788px); opacity: 0.1; } }
      @keyframes drawLine { from { stroke-dashoffset: 100; } to { stroke-dashoffset: 0; } }
      .led   { animation: blinkDot 2.2s ease-in-out infinite; }
      .scan  { animation: scanLine 6.5s linear infinite; }
      .trace { stroke-dasharray: 100; animation: drawLine 1.6s cubic-bezier(.2,.8,.2,1) backwards; }
      .sig1  { stroke-dasharray: 100; animation: drawLine 0.65s ease-out 0.1s backwards; }
      .sig2  { stroke-dasharray: 100; animation: drawLine 1.05s ease-out 0.55s backwards; }
      .sig3  { stroke-dasharray: 100; animation: drawLine 0.55s ease-out 1.3s backwards; }
      .sig4  { stroke-dasharray: 100; animation: drawLine 0.75s ease-out 1.65s backwards; }
      .sig5  { stroke-dasharray: 100; animation: drawLine 0.85s ease-out 2.15s backwards; }
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="847" height="443" rx="14" fill="${bg}" stroke="${border}" stroke-width="1"/>

  <g transform="translate(22, 16) scale(0.92)" fill="none" stroke="${ink}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
    <path pathLength="100" class="sig1" d="M 16,24 C 20,12 26,10 27,20 C 28,30 24,38 30,37 C 37,35 45,20 51,11 C 46,28 38,54 31,66 C 27,72 20,73 19,67 C 19,60 32,49 47,42"/>
    <path pathLength="100" class="sig2" d="M 66,38 C 60,34 52,38 51,46 C 50,52 56,54 62,48 C 65,45 67,40 68,38 C 66,46 66,52 71,52 C 76,52 80,45 84,41 C 80,44 79,52 85,52 C 91,52 95,45 92,40 C 89,37 83,39 83,44 C 85,48 94,46 100,40 C 98,46 98,52 103,52 C 108,52 114,44 117,38 C 113,52 108,67 101,73 C 96,77 91,74 93,67 C 96,60 109,52 121,44 C 123,41 125,38 126,38 C 123,45 123,52 128,52 C 133,52 138,45 141,38 C 139,46 139,52 145,52 C 150,52 155,48 160,44"/>
    <path pathLength="100" class="sig3" d="M 184,14 C 179,28 173,45 170,56 M 204,13 C 199,28 193,45 190,56 M 170,38 C 182,34 198,32 211,33"/>
    <path pathLength="100" class="sig4" d="M 226,38 C 220,34 212,38 211,46 C 210,52 216,54 222,48 C 225,45 227,40 228,38 C 226,46 226,52 232,52 C 237,52 241,45 245,38 C 243,44 241,51 241,52 C 245,44 251,38 256,39 C 260,40 257,49 262,51 C 268,53 280,47 296,43"/>
  </g>

  <line x1="312" y1="68" x2="326" y2="38" stroke="${muted}" stroke-opacity="0.55" stroke-width="1.3" stroke-linecap="round"/>
  <g transform="translate(332, 34) scale(0.56)" fill="none" stroke="${accent}" stroke-width="2.9" stroke-linecap="round" stroke-linejoin="round" opacity="0.92">
    <path pathLength="100" class="sig5" d="M 14,22 C 18,10 24,9 25,19 C 26,29 22,36 28,35 C 35,33 43,19 48,10 C 43,27 36,52 29,63 C 25,69 19,69 18,63 C 18,57 30,47 44,40 M 64,37 C 58,33 50,37 49,45 C 48,51 54,53 60,47 C 63,44 65,39 66,37 C 64,45 64,51 70,51 C 75,51 79,44 83,40 C 79,43 78,51 84,51 C 90,51 94,44 91,39 C 88,36 82,38 82,43 C 84,47 93,45 100,38 M 126,18 C 113,18 102,31 102,44 C 102,55 113,58 125,52 C 138,45 144,30 138,21 C 133,15 123,16 117,22"/>
  </g>

  <text x="34" y="114" font-family="Georgia,'Times New Roman',serif" font-style="italic" font-size="14" letter-spacing="0.4" fill="${sub}">Be water, my friend.</text>

  <rect x="756" y="26" width="60" height="22" rx="11" fill="${pillBg}" stroke="${pillBorder}" stroke-width="1"/>
  <circle cx="770" cy="37" r="3.5" fill="#22C55E" class="led"/>
  <text x="779" y="41" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" font-weight="700" letter-spacing="1.2" fill="${pillTxt}">LIVE</text>

  <text x="816" y="82" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.6" fill="${ink}"><tspan fill="${probeDot}">●</tspan> 040925.XYZ <tspan fill="${muted}">${escapeXml(site.status)} · ${escapeXml(site.ms)}</tspan></text>
  <text x="816" y="110" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="11" letter-spacing="0.6" fill="${muted}">SHANGHAI ${escapeXml(weather.temp)} ${escapeXml(weather.label)} · 31.23°N 121.47°E</text>

  <line x1="32" y1="130" x2="816" y2="130" stroke="${border}" stroke-width="1"/>

  <g clip-path="url(#plot-clip)">
    <g stroke="${grid}" stroke-opacity="${gridOp}" stroke-width="1">
      <line x1="32" y1="164" x2="816" y2="164"/>
      <line x1="32" y1="205" x2="816" y2="205"/>
      <line x1="32" y1="246" x2="816" y2="246"/>
      <line x1="32" y1="288" x2="816" y2="288"/>
${axisLines.join("\n")}
    </g>

    <path d="${areaD}" fill="url(#area-grad)"/>
    <path d="${lineD}" pathLength="100" class="trace" fill="none" stroke="${accent}" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${peak.x.toFixed(1)}" cy="${peak.y.toFixed(1)}" r="4.2" fill="${bg}" stroke="${accent}" stroke-width="2.2"/>
    <text x="${peakLblX.toFixed(1)}" y="${peakLblY.toFixed(1)}" text-anchor="middle" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" font-weight="600" letter-spacing="1" fill="${accent}">PEAK ${peak.v}</text>
    <line class="scan" x1="32" y1="140" x2="32" y2="288" stroke="${scanCol}" stroke-opacity="${scanOp}" stroke-width="1"/>
  </g>

${axisLabels.join("\n")}

  <line x1="32" y1="324" x2="816" y2="324" stroke="${border}" stroke-width="1"/>

  <text x="32" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="${muted}">30 DAYS</text>
  <text x="32" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="${ink}">${sum30d}</text>

  <text x="128" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="${muted}">PAST YEAR</text>
  <text x="128" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="${ink}">${totalYear}</text>

  <text x="236" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="${muted}">ALL TIME</text>
  <text x="236" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" font-weight="700" fill="${ink}">${totalAllTime}</text>

  <text x="348" y="347" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="${muted}">RECENTLY PUSHED REPOS</text>
  <text x="348" y="370" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" font-weight="600" fill="${ink}">${reposStr}</text>
  <text x="348" y="389" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10.5" font-weight="600" fill="${teal}">ACTIVE: ${activeRepo}</text>

  <text x="816" y="347" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="9.5" letter-spacing="1.2" fill="${muted}">UPDATED</text>
  <text x="816" y="370" text-anchor="end" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="12.5" fill="${sub}">${updatedStr}</text>

  <line x1="32" y1="406" x2="816" y2="406" stroke="${border}" stroke-width="1" stroke-dasharray="2 4"/>
  <text x="32" y="428" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="10" letter-spacing="0.4" fill="${muted}">OFF SCREEN  <tspan fill="${sub}">CS2 · LoL</tspan>  /  <tspan fill="${sub}">Peaky Blinders · Breaking Bad · Better Call Saul · Narcos · Prison Break</tspan></text>
</svg>
`;
}

export default async function handler(req, res) {
  const theme = req.query?.theme === "dark" ? "dark" : "light";
  const token = process.env.GITHUB_TOKEN || process.env.GH_TOKEN || "";

  const [{ totalYear, totalAllTime, days }, recentRepos, weather, site] = await Promise.all([
    fetchContributions(token),
    fetchRecentRepos(token),
    fetchShanghaiWeather(),
    probeSite(),
  ]);

  const svg = renderSvg({
    mode: theme,
    totalYear,
    totalAllTime,
    days,
    recentRepos,
    weather,
    site,
    now: new Date(),
  });

  res.setHeader("Content-Type", "image/svg+xml; charset=utf-8");
  res.setHeader("Cache-Control", "public, max-age=0, s-maxage=60, stale-while-revalidate=300");
  res.status(200).send(svg);
}
