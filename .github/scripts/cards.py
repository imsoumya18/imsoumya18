"""Build the README's stats and project cards as SVGs, in the profile's chip theme.

Reads public data from the GitHub GraphQL API (token from GITHUB_TOKEN or GH_TOKEN)
and writes one SVG per card into the output directory given as the first argument.
Standard library only, so the workflow needs no installs.
"""
import json
import os
import sys
import textwrap
import urllib.request
from datetime import datetime, timezone
from xml.sax.saxutils import escape

USER = "imsoumya18"
PINS = ["frameseek", "audio_deepfake_detector", "upsc_bot", "claude-usage-bar", "E-commerce_FAQ", "offcard"]

BG, PANEL, LINE = "#0d1117", "#11161e", "#263040"
CU, CY, TX, MU = "#f0a23b", "#39d0ff", "#e6edf3", "#7d8590"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"

TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"GraphQL error: {out['errors']}")
    return out["data"]


def short(n):
    return f"{n/1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


# ------------------------------------------------------------------ data
def fetch_stats():
    d = gql(
        """query($u:String!){ user(login:$u){
             followers{totalCount}
             contributionsCollection{contributionYears}
             pullRequests{totalCount}
             repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST], includeUserRepositories:false){totalCount}
             repositories(ownerAffiliations:OWNER, isFork:false, first:100){totalCount nodes{stargazerCount}}
           }}""",
        u=USER,
    )["user"]
    commits = 0
    for year in d["contributionsCollection"]["contributionYears"]:
        c = gql(
            """query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){
                 contributionsCollection(from:$f,to:$t){totalCommitContributions restrictedContributionsCount}}}""",
            u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z",
        )["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]
    upstream = gql(
        'query($q:String!){ search(query:$q, type:ISSUE){ issueCount } }',
        q=f"author:{USER} is:pr is:merged -user:{USER}",
    )["search"]["issueCount"]
    return [
        ("STARS EARNED", sum(r["stargazerCount"] for r in d["repositories"]["nodes"])),
        ("COMMITS", commits),
        ("PULL REQUESTS", d["pullRequests"]["totalCount"]),
        ("UPSTREAM MERGES", upstream),
        ("CONTRIBUTED TO", d["repositoriesContributedTo"]["totalCount"]),
        ("REPOSITORIES", d["repositories"]["totalCount"]),
    ]


def fetch_repo(name):
    return gql(
        """query($o:String!,$n:String!){ repository(owner:$o,name:$n){
             name description stargazerCount forkCount primaryLanguage{name color}}}""",
        o=USER, n=name,
    )["repository"]


# ------------------------------------------------------------------ cards
def stats_svg(metrics):
    w, h = 495, 195
    cells = []
    for i, (label, value) in enumerate(metrics):
        col, row = i % 2, i // 2
        x, y = 24 + col * 236, 76 + row * 42
        accent = CU if i % 3 == 0 else CY if i % 3 == 1 else TX
        cells.append(
            f'<g class="cell" style="animation-delay:{0.1 + i * 0.12:.2f}s">'
            f'<rect x="{x}" y="{y - 20}" width="3" height="36" rx="1.5" fill="{accent}"/>'
            f'<text x="{x + 14}" y="{y - 8}" font-family="{MONO}" font-size="11" fill="{MU}" letter-spacing="1.5">{label}</text>'
            f'<text x="{x + 14}" y="{y + 15}" font-family="{SANS}" font-size="22" font-weight="800" fill="{TX}">{short(value)}</text>'
            f"</g>"
        )
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="GitHub stats for {USER}">
<style>
  .cell {{ animation:in .5s ease-out both; }}
  @keyframes in {{ from {{ opacity:0; transform:translateY(4px); }} to {{ opacity:1; transform:none; }} }}
  .led {{ animation:blink 1.6s ease-in-out infinite; }}
  @keyframes blink {{ 50% {{ opacity:.25; }} }}
</style>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>
<text x="24" y="34" font-family="{MONO}" font-size="15" font-weight="700" fill="{CU}" letter-spacing="2">TELEMETRY</text>
<text x="132" y="34" font-family="{MONO}" font-size="12" fill="{MU}" letter-spacing="1">· github.com/{USER}</text>
<circle class="led" cx="{w - 112}" cy="29" r="4.5" fill="{CY}"/>
<text x="{w - 24}" y="34" text-anchor="end" font-family="{MONO}" font-size="11" fill="{MU}">{stamp}</text>
<path d="M24 46 H{w - 24}" stroke="{LINE}" stroke-dasharray="3 5"/>
{"".join(cells)}
</svg>'''


def pin_svg(r):
    w, h = 400, 150
    desc = r["description"] or "No description."
    lines = textwrap.wrap(desc, 50)[:3]
    if len(textwrap.wrap(desc, 50)) > 3:
        lines[-1] = lines[-1][:47].rstrip() + "…"
    desc_svg = "".join(
        f'<text x="22" y="{64 + i * 18}" font-family="{SANS}" font-size="13" fill="#c9d1d9">{escape(l)}</text>'
        for i, l in enumerate(lines)
    )
    lang = r["primaryLanguage"] or {"name": "—", "color": MU}
    stars, forks = r["stargazerCount"], r["forkCount"]
    meta = (
        f'<circle cx="28" cy="{h - 18}" r="5.5" fill="{lang["color"] or MU}"/>'
        f'<text x="40" y="{h - 14}" font-family="{SANS}" font-size="12.5" fill="#c9d1d9">{escape(lang["name"])}</text>'
    )
    x = 40 + len(lang["name"]) * 7.4 + 22
    if stars:
        meta += f'<text x="{x:.0f}" y="{h - 14}" font-family="{MONO}" font-size="12.5" fill="{CU}">★ {short(stars)}</text>'
        x += 22 + len(short(stars)) * 8 + 14
    if forks:
        meta += f'<text x="{x:.0f}" y="{h - 14}" font-family="{MONO}" font-size="12.5" fill="{CY}">⑂ {short(forks)}</text>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(r["name"])}">
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>
<rect x="0" y="22" width="3" height="26" rx="1.5" fill="{CU}"/>
<text x="22" y="40" font-family="{MONO}" font-size="16" font-weight="700" fill="{CU}">{escape(r["name"])}</text>
<text x="{w - 18}" y="40" text-anchor="end" font-family="{MONO}" font-size="10" fill="{MU}" letter-spacing="1.5">REF DESIGN</text>
{desc_svg}
<path d="M22 {h - 36} H{w - 22}" stroke="{LINE}" stroke-dasharray="3 5"/>
{meta}
</svg>'''


def main():
    if not TOKEN:
        raise SystemExit("Set GITHUB_TOKEN or GH_TOKEN.")
    out = sys.argv[1] if len(sys.argv) > 1 else "dist"
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "stats.svg"), "w") as f:
        f.write(stats_svg(fetch_stats()))
    for name in PINS:
        with open(os.path.join(out, f"pin-{name}.svg"), "w") as f:
            f.write(pin_svg(fetch_repo(name)))
    print(f"wrote {1 + len(PINS)} cards to {out}")


if __name__ == "__main__":
    main()
