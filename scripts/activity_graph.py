"""Draw an animated contribution activity graph for the profile README.

Reads the last DAYS days of contributions from the GitHub GraphQL API and
writes an SVG in the same style as the cards in assets/.

Usage: GITHUB_TOKEN=... python scripts/activity_graph.py <username> <output.svg>
"""
import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from xml.sax.saxutils import escape

DAYS = 31
W, H = 860, 330
LEFT, RIGHT, TOP, BOTTOM = 56, 34, 90, 46

BG = "#0d1117"
CYAN = "#00d4ff"
PURPLE = "#8b7cf6"
TEXT = "#e6edf3"
DIM = "#8b949e"
GRID = "#21262d"
MONO = "'JetBrains Mono','Fira Code','Cascadia Code',Consolas,'Courier New',monospace"
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def fetch(login, token):
    to = date.today()
    start = to - timedelta(days=DAYS - 1)
    body = json.dumps({"query": QUERY, "variables": {
        "login": login, "from": f"{start}T00:00:00Z", "to": f"{to}T23:59:59Z"}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"bearer {token}", "Content-Type": "application/json",
        "User-Agent": "profile-activity-graph"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    counts = {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}
    days = [start + timedelta(days=i) for i in range(DAYS)]
    return [(d, counts.get(d.isoformat(), 0)) for d in days]


def f(x):
    return f"{x:.1f}".rstrip("0").rstrip(".")


def nice_max(v):
    for step in (4, 8, 12, 20, 40, 60, 100, 200, 400, 1000):
        if v <= step:
            return step
    return ((v // 500) + 1) * 500


def render(series):
    plot_w, plot_h = W - LEFT - RIGHT, H - TOP - BOTTOM
    top_val = nice_max(max(c for _, c in series) or 1)
    n = len(series)
    pts = [(LEFT + i * plot_w / (n - 1), TOP + plot_h - c * plot_h / top_val) for i, (_, c) in enumerate(series)]
    base = TOP + plot_h

    # smooth line through the points (Catmull-Rom converted to cubic Bezier)
    d = f"M{f(pts[0][0])} {f(pts[0][1])}"
    for i in range(n - 1):
        p0, p1, p2 = pts[max(i - 1, 0)], pts[i], pts[i + 1]
        p3 = pts[min(i + 2, n - 1)]
        lo, hi = min(p1[1], p2[1]), max(p1[1], p2[1])  # keep controls inside the segment: no overshoot
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, max(lo, min(hi, p1[1] + (p2[1] - p0[1]) / 6)))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, max(lo, min(hi, p2[1] - (p3[1] - p1[1]) / 6)))
        d += f" C{f(c1[0])} {f(c1[1])} {f(c2[0])} {f(c2[1])} {f(p2[0])} {f(p2[1])}"
    area = d + f" L{f(pts[-1][0])} {f(base)} L{f(pts[0][0])} {f(base)} Z"
    line_len = 2 * plot_w + 2 * plot_h  # safe upper bound for the dash trick

    grid = []
    for k in range(5):
        v = top_val * k / 4
        y = base - plot_h * k / 4
        grid.append(f'<path d="M{LEFT} {f(y)} H{W - RIGHT}" stroke="{GRID}"/>')
        grid.append(f'<text class="axis" x="{LEFT - 12}" y="{f(y + 4)}" text-anchor="end">{int(v)}</text>')
    for i in list(range(0, n - 3, 5)) + [n - 1]:
        anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
        grid.append(f'<text class="axis" x="{f(pts[i][0])}" y="{base + 24}" text-anchor="{anchor}">'
                    f'{series[i][0].strftime("%d %b")}</text>')

    dots = []
    for i, ((day, c), (x, y)) in enumerate(zip(series, pts)):
        if c == 0:
            continue
        begin = 0.4 + 1.6 * i / (n - 1)
        dots.append(
            f'<circle cx="{f(x)}" cy="{f(y)}" r="0" fill="{BG}" stroke="{CYAN}" stroke-width="2">'
            f'<title>{c} on {day.strftime("%d %b")}</title>'
            f'<animate attributeName="r" values="0;5;3.5" begin="{f(begin)}s" dur="0.4s" fill="freeze"/></circle>')

    total = sum(c for _, c in series)
    busiest = max(series, key=lambda s: s[1])
    active = sum(1 for _, c in series if c)
    summary = f"{total} contributions in the last {n} days, active on {active} of them"
    if busiest[1]:
        summary += f", busiest {busiest[0].strftime('%d %b')} ({busiest[1]})"

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(summary)}">
<style>
  .h {{ font-family: {SANS}; font-size: 20px; font-weight: 600; fill: {TEXT}; }}
  .sub {{ font-family: {MONO}; font-size: 13px; fill: {DIM}; }}
  .axis {{ font-family: {MONO}; font-size: 11px; fill: {DIM}; }}
</style>
<defs>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{CYAN}"/><stop offset="0.5" stop-color="#302b63"/><stop offset="1" stop-color="{CYAN}"/>
    <animateTransform attributeName="gradientTransform" type="rotate" values="0 .5 .5;360 .5 .5" dur="8s" repeatCount="indefinite"/>
  </linearGradient>
  <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="{CYAN}" stop-opacity=".35"/><stop offset="1" stop-color="{PURPLE}" stop-opacity="0"/>
  </linearGradient>
  <linearGradient id="stroke" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="{PURPLE}"/><stop offset="1" stop-color="{CYAN}"/>
  </linearGradient>
</defs>
<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="14" fill="{BG}" stroke="url(#edge)" stroke-width="1.5"/>
<text class="h" x="30" y="40">Contribution activity</text>
<text class="sub" x="30" y="60">{escape(summary)}</text>
{chr(10).join(grid)}
<path d="{area}" fill="url(#fill)" opacity="0"><animate attributeName="opacity" from="0" to="1" begin="1.2s" dur="0.8s" fill="freeze"/></path>
<path d="{d}" fill="none" stroke="url(#stroke)" stroke-width="2.5" stroke-linecap="round" stroke-dasharray="{line_len}" stroke-dashoffset="{line_len}">
  <animate attributeName="stroke-dashoffset" to="0" begin="0.3s" dur="2s" fill="freeze"/>
</path>
{chr(10).join(dots)}
</svg>
'''


def main():
    login, out = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(render(fetch(login, token)))
    print("wrote", out)


if __name__ == "__main__":
    main()
