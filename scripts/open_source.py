"""Draw the open source card for the profile README from merged pull requests.

Finds pull requests by <username> that were merged into repositories owned by
someone else, groups them by repository and writes an animated SVG in the
same style as the other cards. Runs daily in the workflow, so a newly merged
PR shows up on its own.

Usage: GITHUB_TOKEN=... python scripts/open_source.py <username> <output.svg>
Optional: EXCLUDE_OWNERS="org1 org2" leaves out repositories of those owners.
"""
import json
import os
import re
import sys
import urllib.request
from xml.sax.saxutils import escape

W = 860
MAX_REPOS = 5
MAX_PRS_PER_REPO = 3

BG = "#0d1117"
CYAN = "#00d4ff"
PURPLE = "#8b7cf6"
TEXT = "#e6edf3"
SOFT = "#c9d1d9"
DIM = "#8b949e"
MONO = "'JetBrains Mono','Fira Code','Cascadia Code',Consolas,'Courier New',monospace"
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"

QUERY = """
query($q: String!) {
  search(query: $q, type: ISSUE, first: 100) {
    nodes {
      ... on PullRequest {
        title number url mergedAt
        repository { nameWithOwner description }
      }
    }
  }
}
"""


def fetch(login, token, exclude):
    q = f"is:pr is:merged author:{login} -user:{login} " + " ".join(f"-user:{o}" for o in exclude)
    body = json.dumps({"query": QUERY, "variables": {"q": q.strip()}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": f"bearer {token}", "Content-Type": "application/json",
        "User-Agent": "profile-open-source-card"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors']}")
    return [n for n in data["data"]["search"]["nodes"] if n]


def tidy(title):
    """'feat(ui): improve scrolling' -> 'Improve scrolling'."""
    t = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", title).strip()
    return t[:1].upper() + t[1:]


def cut(text, n):
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def group(prs):
    repos = {}
    for pr in prs:
        repos.setdefault(pr["repository"]["nameWithOwner"], {
            "desc": pr["repository"]["description"] or "", "prs": []})["prs"].append(pr)
    for r in repos.values():
        r["prs"].sort(key=lambda p: p["mergedAt"], reverse=True)
    return sorted(repos.items(), key=lambda kv: kv[1]["prs"][0]["mergedAt"], reverse=True)


def render(login, prs):
    groups = group(prs)
    shown = groups[:MAX_REPOS]
    total, n_repos = len(prs), len(groups)

    MAIN_X, PR_X, TXT_X = 44, 84, 108
    HEAD, ROW, GAP = 46, 38, 30
    top = 92
    colours = [CYAN, PURPLE]

    body = []
    t, y = 0.4, top
    last_y = y
    for gi, (name, info) in enumerate(shown):
        col = colours[gi % 2]
        rows = [(f"#{p['number']}", tidy(p["title"])) for p in info["prs"][:MAX_PRS_PER_REPO]]
        extra = len(info["prs"]) - len(rows)
        if extra > 0:
            rows.append(("", f"+ {extra} more merged"))
        last_y = y + HEAD + ROW * (len(rows) - 1)
        lane = last_y - y + 10

        desc_x = MAIN_X + 22 + len(name) * 9.6 + 14
        desc = cut(info["desc"], max(0, int((W - 30 - 110 - desc_x) / 6.7)))
        merged = len(info["prs"])
        badge = f"{merged} merged"

        body.append(
            f'<circle cx="{MAIN_X}" cy="{y}" r="0" fill="{BG}" stroke="{col}" stroke-width="3">'
            f'<animate attributeName="r" values="0;10;8" begin="{f(t)}s" dur="0.4s" fill="freeze"/></circle>')
        body.append(
            f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{f(t + 0.1)}s" dur="0.4s" fill="freeze"/>'
            f'<text class="repo" x="{MAIN_X + 22}" y="{y + 5}">{escape(name)}</text>'
            f'<text class="desc" x="{f(desc_x)}" y="{y + 5}">{escape(desc)}</text>'
            f'<text class="num" x="{W - 30}" y="{y + 5}" text-anchor="end" fill="{col}">{badge}</text></g>')
        body.append(
            f'<path d="M{MAIN_X} {y + 8} V{y + 8 + lane}" stroke="{col}" stroke-opacity=".45" stroke-width="2" '
            f'stroke-dasharray="{lane}" stroke-dashoffset="{lane}" fill="none">'
            f'<animate attributeName="stroke-dashoffset" to="0" begin="{f(t + 0.3)}s" dur="{f(0.35 * len(rows))}s" fill="freeze"/></path>')
        t += 0.5
        for i, (num, title) in enumerate(rows):
            ry = y + HEAD + ROW * i
            more = num == ""
            curve = f"M{MAIN_X} {ry - 24} C{MAIN_X} {ry - 6} {PR_X - 20} {ry} {PR_X - 7} {ry}"
            body.append(
                f'<path d="{curve}" stroke="{col}" stroke-width="2" fill="none" stroke-dasharray="70" stroke-dashoffset="70"'
                f'{" stroke-opacity=\".5\"" if more else ""}>'
                f'<animate attributeName="stroke-dashoffset" to="0" begin="{f(t)}s" dur="0.35s" fill="freeze"/></path>')
            body.append(
                f'<circle cx="{PR_X}" cy="{ry}" r="0" fill="{col}"{" fill-opacity=\".5\"" if more else ""}>'
                f'<animate attributeName="r" values="0;8;6" begin="{f(t + 0.3)}s" dur="0.35s" fill="freeze"/></circle>')
            body.append(
                f'<g opacity="0" transform="translate(16 0)">'
                f'<animate attributeName="opacity" from="0" to="1" begin="{f(t + 0.35)}s" dur="0.4s" fill="freeze"/>'
                f'<animateTransform attributeName="transform" type="translate" from="16 0" to="0 0" begin="{f(t + 0.35)}s" dur="0.4s" fill="freeze"/>'
                f'<text class="{"more" if more else "pr"}" x="{TXT_X}" y="{ry + 5}">{escape(cut(title, 78))}</text>'
                f'<text class="num" x="{W - 30}" y="{ry + 5}" text-anchor="end" fill="{DIM}">{num}</text></g>')
            t += 0.4
        y = last_y + GAP + 16
        t += 0.2

    hidden = n_repos - len(shown)
    footer = ""
    if hidden > 0:
        footer = f'<text class="sub" x="30" y="{last_y + 46}">+ {hidden} more project{"s" if hidden > 1 else ""}</text>'
        last_y += 24
    if not shown:
        body.append(f'<text class="pr" x="30" y="{top + 10}">No merged pull requests yet. Watch this space.</text>')
        last_y = top + 10

    H = last_y + 34
    sub = f"$ gh search prs --author {login} --merged   # {total} merged, {n_repos} project{'s' if n_repos != 1 else ''}"
    label = f"Merged open source pull requests by {login}: {total} across {n_repos} projects. " + "; ".join(
        f"{n}: {len(i['prs'])}" for n, i in groups)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(label)}">
<style>
  .h {{ font-family: {SANS}; font-size: 20px; font-weight: 600; fill: {TEXT}; }}
  .sub {{ font-family: {MONO}; font-size: 13px; fill: {DIM}; }}
  .repo {{ font-family: {MONO}; font-size: 16px; font-weight: 700; fill: {TEXT}; }}
  .desc {{ font-family: {SANS}; font-size: 13px; fill: {DIM}; }}
  .pr {{ font-family: {SANS}; font-size: 15px; fill: {SOFT}; }}
  .more {{ font-family: {SANS}; font-size: 14px; font-style: italic; fill: {DIM}; }}
  .num {{ font-family: {MONO}; font-size: 14px; }}
</style>
<defs>
  <linearGradient id="edge" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{CYAN}"/><stop offset="0.5" stop-color="#302b63"/><stop offset="1" stop-color="{CYAN}"/>
    <animateTransform attributeName="gradientTransform" type="rotate" values="0 .5 .5;360 .5 .5" dur="8s" repeatCount="indefinite"/>
  </linearGradient>
</defs>
<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="14" fill="{BG}" stroke="url(#edge)" stroke-width="1.5"/>
<text class="h" x="30" y="40">Merged open source contributions</text>
<text class="sub" x="30" y="62">{escape(sub)}</text>
{chr(10).join(body)}
{footer}
</svg>
'''


def main():
    login, out = sys.argv[1], sys.argv[2]
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    exclude = os.environ.get("EXCLUDE_OWNERS", "").split()
    prs = fetch(login, token, exclude)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(render(login, prs))
    print(f"wrote {out}: {len(prs)} merged PRs")


if __name__ == "__main__":
    main()
