"""Build every stat card on the profile README as an SVG, in the profile's chip theme.

Data comes only from first-party sources: the GitHub GraphQL API (token from
GITHUB_TOKEN or GH_TOKEN) and LeetCode's public GraphQL endpoint. No card service
sits in between. Writes one SVG per card into the directory given as the first
argument. Standard library only, so the workflow needs no installs.
"""
import json
import os
import sys
import textwrap
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

USER = "imsoumya18"
LEETCODE_USER = "imsoumya18"
README = "README.md"
SHOW_COMMITS = 8  # newest merged PRs / landed commits listed per repo; the rest go behind a "+N more" link
PINS = ["frameseek", "audio_deepfake_detector", "upsc_bot", "claude-usage-bar", "E-commerce_FAQ", "offcard"]
IST = timezone(timedelta(hours=5, minutes=30))

BG, PANEL, LINE, EMPTY = "#0d1117", "#11161e", "#263040", "#161b22"
CU, CY, TX, MU, BODY, RED = "#34d399", "#39d0ff", "#e6edf3", "#7d8590", "#c9d1d9", "#f85149"
HEAT = [EMPTY, "#0f2e24", "#145c44", "#1f9a6e", CU]  # copper ramp, none → most
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
TODAY = datetime.now(IST).date()


# ------------------------------------------------------------------ helpers
def post(url, payload, headers):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=40) as r:
        out = json.load(r)
    if out.get("errors"):
        raise SystemExit(f"GraphQL error from {url}: {out['errors']}")
    return out["data"]


def gql(query, **variables):
    return post("https://api.github.com/graphql", {"query": query, "variables": variables},
                {"Authorization": f"bearer {TOKEN}"})


def short(n):
    return f"{n/1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def fmt_day(d):
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}" if d else "—"


def frame(w, h, title, sub, extra_style=""):
    """Card shell shared by every card: border, copper title, dashed rule."""
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)} {escape(sub)}">
<style>
  .in {{ animation:in .5s ease-out both; }}
  @keyframes in {{ from {{ opacity:0; transform:translateY(4px); }} to {{ opacity:1; transform:none; }} }}
  .led {{ animation:blink 1.6s ease-in-out infinite; }}
  @keyframes blink {{ 50% {{ opacity:.25; }} }}
  {extra_style}
</style>
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="10" fill="{BG}" stroke="{LINE}"/>
<text x="24" y="34" font-family="{MONO}" font-size="15" font-weight="700" fill="{CU}" letter-spacing="2">{escape(title)}</text>
<text x="{24 + len(title) * 11 + 10}" y="34" font-family="{MONO}" font-size="12" fill="{MU}">· {escape(sub)}</text>
<path d="M24 46 H{w - 24}" stroke="{LINE}" stroke-dasharray="3 5"/>
'''


def heat_level(n, peak):
    if n <= 0:
        return 0
    return min(4, 1 + int(3 * n / max(peak, 1)))


def heatmap(days, x0, y0, cell, gap, weeks=53, labels=True):
    """GitHub-style grid for the last `weeks` weeks ending today. days: {date: count}."""
    end = TODAY
    start = end - timedelta(days=end.weekday() + 1 + 7 * (weeks - 1))  # a Sunday
    if start.weekday() != 6:
        start -= timedelta(days=(start.weekday() + 1) % 7)
    peak = max([days.get(start + timedelta(i), 0) for i in range((end - start).days + 1)] or [1])
    pitch = cell + gap
    out, last_label_col = [], -9
    for col in range(weeks):
        week_start = start + timedelta(days=7 * col)
        if labels and (col == 0 or week_start.month != (week_start - timedelta(7)).month) and col - last_label_col >= 3:
            out.append(f'<text x="{x0 + col * pitch}" y="{y0 - 6}" font-family="{MONO}" font-size="10" fill="{MU}">{MONTHS[week_start.month - 1]}</text>')
            last_label_col = col
        for row in range(7):
            d = week_start + timedelta(days=row)
            if d > end:
                break
            n = days.get(d, 0)
            out.append(f'<rect x="{x0 + col * pitch}" y="{y0 + row * pitch}" width="{cell}" height="{cell}" rx="2" '
                       f'fill="{HEAT[heat_level(n, peak)]}"><title>{n} on {d}</title></rect>')
    return "".join(out)


def bars(items, x0, y0, width, color):
    """Ranked horizontal bars with a language-colour dot and a share percentage."""
    total = sum(v for _, _, v in items) or 1
    out = []
    for i, (name, dot, v) in enumerate(items):
        y = y0 + i * 26
        share = v / total
        out.append(
            f'<g class="in" style="animation-delay:{.1 + i * .1:.1f}s">'
            f'<circle cx="{x0 + 5}" cy="{y - 4}" r="5" fill="{dot or MU}"/>'
            f'<text x="{x0 + 16}" y="{y}" font-family="{SANS}" font-size="12.5" fill="{BODY}">{escape(name)}</text>'
            f'<text x="{x0 + width}" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" fill="{TX}">{share * 100:.0f}%</text>'
            f'<rect x="{x0 + 16}" y="{y + 5}" width="{width - 16}" height="4" rx="2" fill="{EMPTY}"/>'
            f'<rect x="{x0 + 16}" y="{y + 5}" width="{max(3, (width - 16) * share):.1f}" height="4" rx="2" fill="{color}" opacity="{1 - i * .15:.2f}"/>'
            f"</g>")
    return "".join(out)


# ------------------------------------------------------------------ data
def fetch_github():
    u = gql(
        """query($u:String!){ user(login:$u){
             id
             contributionsCollection{contributionYears}
             pullRequests{totalCount}
             repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST], includeUserRepositories:false){totalCount}
             repositories(ownerAffiliations:OWNER, isFork:false, first:100){
               totalCount nodes{ name stargazerCount primaryLanguage{name color} defaultBranchRef{name} } }
           }}""",
        u=USER,
    )["user"]

    days, commits, commit_langs, colors = {}, 0, Counter(), {}
    for year in u["contributionsCollection"]["contributionYears"]:
        c = gql(
            """query($u:String!,$f:DateTime!,$t:DateTime!){ user(login:$u){ contributionsCollection(from:$f,to:$t){
                 totalCommitContributions restrictedContributionsCount
                 contributionCalendar{ weeks{ contributionDays{ date contributionCount } } }
                 commitContributionsByRepository(maxRepositories:100){
                   repository{ primaryLanguage{name color} } contributions{totalCount} } }}}""",
            u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z",
        )["user"]["contributionsCollection"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]
        for w in c["contributionCalendar"]["weeks"]:
            for d in w["contributionDays"]:
                days[date.fromisoformat(d["date"])] = d["contributionCount"]
        for r in c["commitContributionsByRepository"]:
            lang = r["repository"]["primaryLanguage"]
            if lang:
                commit_langs[lang["name"]] += r["contributions"]["totalCount"]
                colors[lang["name"]] = lang["color"]

    repos = u["repositories"]["nodes"]
    repo_langs = Counter()
    for r in repos:
        if r["primaryLanguage"]:
            repo_langs[r["primaryLanguage"]["name"]] += 1
            colors[r["primaryLanguage"]["name"]] = r["primaryLanguage"]["color"]

    hours = Counter()
    for r in repos:
        if not r["defaultBranchRef"]:
            continue
        cursor = None
        for _ in range(10):  # up to 1,000 commits per repo
            h = gql(
                """query($o:String!,$n:String!,$id:ID!,$c:String){ repository(owner:$o,name:$n){ defaultBranchRef{ target{
                     ... on Commit{ history(first:100, after:$c, author:{id:$id}){
                       pageInfo{hasNextPage endCursor} nodes{authoredDate} } } } } } }""",
                o=USER, n=r["name"], id=u["id"], c=cursor,
            )["repository"]["defaultBranchRef"]["target"]["history"]
            for n in h["nodes"]:
                hours[datetime.fromisoformat(n["authoredDate"].replace("Z", "+00:00")).astimezone(IST).hour] += 1
            if not h["pageInfo"]["hasNextPage"]:
                break
            cursor = h["pageInfo"]["endCursor"]

    return {
        "metrics": [
            ("STARS EARNED", sum(r["stargazerCount"] for r in repos)),
            ("COMMITS", commits),
            ("PULL REQUESTS", u["pullRequests"]["totalCount"]),
            ("UPSTREAM LANDED", None),  # filled in from fetch_upstream()
            ("CONTRIBUTED TO", u["repositoriesContributedTo"]["totalCount"]),
            ("REPOSITORIES", u["repositories"]["totalCount"]),
        ],
        "days": days,
        "commit_langs": [(k, colors.get(k), v) for k, v in commit_langs.most_common(5)],
        "repo_langs": [(k, colors.get(k), v) for k, v in repo_langs.most_common(5)],
        "hours": [hours.get(h, 0) for h in range(24)],
    }


def rest(path):
    req = urllib.request.Request(f"https://api.github.com/{path}",
                                 headers={"Authorization": f"bearer {TOKEN}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def fetch_upstream():
    """USER's contributions that landed in other people's repos, one list per repo.

    Merged PRs are listed as PRs. A commit on the default branch is listed on its own
    only when no merged PR of USER's covers it: either USER authored it (a maintainer
    cherry-picked it and closed the PR) or it credits USER as co-author (a maintainer
    carried the work in their own PR).
    Repos are found from every PR USER has opened elsewhere, open or closed.
    """
    items, page = [], 1
    while True:
        res = rest(f"search/issues?q=author:{USER}+is:pr+-user:{USER}&per_page=100&page={page}")
        items += res["items"]
        if len(res["items"]) < 100:
            break
        page += 1

    canon, repos = {}, {}
    for name in {i["repository_url"].split("/repos/")[1] for i in items}:
        try:
            info = rest(f"repos/{name}")
        except urllib.error.HTTPError:
            continue  # deleted or private repo
        if info["owner"]["login"].lower() != USER.lower():
            canon[name] = info

    for i in items:
        info = canon.get(i["repository_url"].split("/repos/")[1])
        merged = (i.get("pull_request") or {}).get("merged_at")
        if info and merged:
            r = repos.setdefault(info["full_name"], {"stars": info["stargazers_count"], "items": []})
            r["items"].append({"kind": "pr", "label": f"#{i['number']}", "url": i["html_url"],
                               "date": merged[:10], "title": i["title"]})

    for info in canon.values():
        name = info["full_name"]
        try:
            commits = rest(f"repos/{name}/commits?author={USER}&sha={info['default_branch']}&per_page=100")
        except urllib.error.HTTPError:
            continue
        # Commits where a maintainer carried USER's work in their own PR and credited
        # USER with a Co-authored-by trailer. Commit search covers the default branch only.
        try:
            found = rest(f"search/commits?q=repo:{name}+co-authored-by+{USER}&per_page=100")["items"]
        except urllib.error.HTTPError:
            found = []
        coauthored = [c for c in found
                      if f"co-authored-by: {USER.lower()} " in c["commit"]["message"].lower()]
        seen = {c["sha"] for c in commits}
        for c, note in [(c, "landed as a commit; PR closed") for c in commits] + \
                       [(c, "co-authored; maintainer carried the PR") for c in coauthored if c["sha"] not in seen]:
            prs = rest(f"repos/{name}/commits/{c['sha']}/pulls")
            if any(p["user"]["login"].lower() == USER.lower() and p.get("merged_at") for p in prs):
                continue  # already listed as a merged PR
            r = repos.setdefault(name, {"stars": info["stargazers_count"], "items": []})
            r["items"].append({"kind": "commit", "label": c["sha"][:7], "url": c["html_url"],
                               "date": c["commit"]["author"]["date"][:10],
                               "title": f"[{note}] " + c["commit"]["message"].split("\n")[0]})

    for r in repos.values():
        r["items"].sort(key=lambda x: x["date"], reverse=True)
    return dict(sorted(repos.items(), key=lambda kv: kv[1]["items"][0]["date"], reverse=True))


def upstream_md(repos):
    rows = ["| Repository | ⭐ | Merged PRs · landed commits |", "| :-- | :-: | :-- |"]
    raw = f"https://raw.githubusercontent.com/{USER}/{USER}/cards"
    for name, r in repos.items():
        links = " ".join(
            f'[`{x["label"]}`]({x["url"]} "{x["title"].replace(chr(34), chr(39))[:120]}")'
            for x in r["items"][:SHOW_COMMITS])
        extra = len(r["items"]) - SHOW_COMMITS
        if extra > 0:
            links += f" [+{extra} more](https://github.com/{name}/pulls?q=is%3Apr+author%3A{USER}+is%3Amerged)"
        rows.append(f'| [**{name}**](https://github.com/{name}) | '
                    f'<img src="{raw}/stars-{name.replace("/", "__")}.svg" alt="stars"/> | {links} |')
    return "\n".join(rows)


def update_readme(repos):
    """Rewrite the table between the UPSTREAM markers in README.md, if the file is here."""
    if not os.path.exists(README):
        return
    text = open(README).read()
    start, end = "<!-- UPSTREAM:START -->", "<!-- UPSTREAM:END -->"
    if start not in text or end not in text:
        return
    head, rest_ = text.split(start, 1)
    _, tail = rest_.split(end, 1)
    with open(README, "w") as f:
        f.write(f"{head}{start}\n{upstream_md(repos)}\n{end}{tail}")


def fetch_repo(name):
    return gql(
        """query($o:String!,$n:String!){ repository(owner:$o,name:$n){
             name description stargazerCount forkCount primaryLanguage{name color}}}""",
        o=USER, n=name,
    )["repository"]


def fetch_leetcode():
    d = post(
        "https://leetcode.com/graphql",
        {"query": """query($u:String!){ allQuestionsCount{difficulty count}
                       matchedUser(username:$u){ profile{ranking}
                         submitStatsGlobal{acSubmissionNum{difficulty count}}
                         userCalendar{streak totalActiveDays submissionCalendar} } }""",
         "variables": {"u": LEETCODE_USER}},
        {"Referer": "https://leetcode.com", "User-Agent": "Mozilla/5.0 (profile-readme-cards)"},
    )
    m = d["matchedUser"]
    totals = {q["difficulty"]: q["count"] for q in d["allQuestionsCount"]}
    solved = {q["difficulty"]: q["count"] for q in m["submitStatsGlobal"]["acSubmissionNum"]}
    cal = {datetime.fromtimestamp(int(ts), timezone.utc).date(): n
           for ts, n in json.loads(m["userCalendar"]["submissionCalendar"]).items()}
    return {"totals": totals, "solved": solved, "rank": m["profile"]["ranking"],
            "active_days": m["userCalendar"]["totalActiveDays"], "days": cal}


# ------------------------------------------------------------------ cards
def stats_svg(metrics):
    w, h = 495, 195
    cells = []
    for i, (label, value) in enumerate(metrics):
        col, row = i % 2, i // 2
        x, y = 24 + col * 236, 76 + row * 42
        accent = CU if i % 3 == 0 else CY if i % 3 == 1 else TX
        cells.append(
            f'<g class="in" style="animation-delay:{0.1 + i * 0.12:.2f}s">'
            f'<rect x="{x}" y="{y - 20}" width="3" height="36" rx="1.5" fill="{accent}"/>'
            f'<text x="{x + 14}" y="{y - 8}" font-family="{MONO}" font-size="11" fill="{MU}" letter-spacing="1.5">{label}</text>'
            f'<text x="{x + 14}" y="{y + 15}" font-family="{SANS}" font-size="22" font-weight="800" fill="{TX}">{short(value)}</text>'
            f"</g>")
    return (frame(w, h, "TELEMETRY", f"github.com/{USER}")
            + f'<circle class="led" cx="{w - 112}" cy="29" r="4.5" fill="{CY}"/>'
            + f'<text x="{w - 24}" y="34" text-anchor="end" font-family="{MONO}" font-size="11" fill="{MU}">{TODAY}</text>'
            + "".join(cells) + "</svg>")


def streaks(days):
    active = sorted(d for d, n in days.items() if n > 0 and d <= TODAY)
    total = sum(n for d, n in days.items() if d <= TODAY)
    longest, run_start, best = 0, None, (None, None)
    prev = None
    for d in active:
        run_start = d if prev is None or (d - prev).days != 1 else run_start
        if (d - run_start).days + 1 > longest:
            longest, best = (d - run_start).days + 1, (run_start, d)
        prev = d
    # current streak counts back from today, or from yesterday if today has nothing yet
    cur, d = 0, TODAY if days.get(TODAY, 0) > 0 else TODAY - timedelta(1)
    cur_end = d
    while days.get(d, 0) > 0:
        cur, d = cur + 1, d - timedelta(1)
    first = min(days) if days else TODAY
    return total, first, cur, (d + timedelta(1), cur_end) if cur else (None, None), longest, best


def streak_svg(days):
    w, h = 495, 195
    total, first, cur, (cs, ce), longest, (ls, le) = streaks(days)
    r = 38
    circ = 2 * 3.14159 * r
    fill = min(1, cur / max(longest, 1))
    ring = (f'<circle cx="247.5" cy="112" r="{r}" fill="none" stroke="{EMPTY}" stroke-width="6"/>'
            f'<circle class="arc" cx="247.5" cy="112" r="{r}" fill="none" stroke="{CU}" stroke-width="6" stroke-linecap="round" '
            f'stroke-dasharray="{circ * fill:.1f} {circ:.1f}" transform="rotate(-90 247.5 112)"/>')

    def side(x, value, label, sub, color):
        return (f'<g class="in"><text x="{x}" y="106" text-anchor="middle" font-family="{SANS}" font-size="26" font-weight="800" fill="{TX}">{short(value)}</text>'
                f'<text x="{x}" y="130" text-anchor="middle" font-family="{MONO}" font-size="10.5" fill="{color}" letter-spacing="1.5">{label}</text>'
                f'<text x="{x}" y="150" text-anchor="middle" font-family="{MONO}" font-size="10" fill="{MU}">{sub}</text></g>')

    cur_sub = f"{MONTHS[cs.month - 1]} {cs.day} – {MONTHS[ce.month - 1]} {ce.day}" if cur else "start one today"
    long_sub = f"{MONTHS[ls.month - 1]} {ls.day} '{ls.year % 100:02d} – {MONTHS[le.month - 1]} {le.day} '{le.year % 100:02d}" if ls else "—"
    return (frame(w, h, "UPTIME", "contribution streaks", ".arc{animation:draw 1.2s ease-out both}@keyframes draw{from{stroke-dasharray:0 999}}")
            + side(90, total, "CONTRIBUTIONS", f"since {MONTHS[first.month - 1]} {first.year}", MU)
            + ring
            + f'<text x="247.5" y="121" text-anchor="middle" font-family="{SANS}" font-size="28" font-weight="800" fill="{TX}">{cur}</text>'
            + f'<text x="247.5" y="176" text-anchor="middle" font-family="{MONO}" font-size="10.5" fill="{CU}" letter-spacing="1.5">CURRENT STREAK</text>'
            + f'<text x="247.5" y="66" text-anchor="middle" font-family="{MONO}" font-size="10" fill="{MU}">{cur_sub}</text>'
            + side(405, longest, "LONGEST STREAK", long_sub, CY)
            + f'<path d="M165 70 V160 M330 70 V160" stroke="{LINE}" stroke-dasharray="3 5"/>'
            + "</svg>")


def activity_svg(days):
    w, h = 1000, 232
    last_year = sum(n for d, n in days.items() if TODAY - timedelta(365) < d <= TODAY)
    grid = heatmap(days, 56, 78, 14, 3)
    legend = "".join(f'<rect x="{w - 118 + i * 16}" y="{h - 24}" width="12" height="12" rx="2" fill="{c}"/>' for i, c in enumerate(HEAT))
    daylabels = "".join(f'<text x="20" y="{78 + r * 17 + 11}" font-family="{MONO}" font-size="10" fill="{MU}">{t}</text>'
                        for r, t in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    return (frame(w, h, "SIGNAL", "contributions, last 12 months")
            + f'<text x="{w - 24}" y="34" text-anchor="end" font-family="{MONO}" font-size="12" fill="{TX}"><tspan fill="{CU}" font-weight="700">{last_year:,}</tspan> contributions</text>'
            + daylabels + grid
            + f'<text x="{w - 126}" y="{h - 14}" text-anchor="end" font-family="{MONO}" font-size="10" fill="{MU}">less</text>{legend}'
            + f'<text x="{w - 34}" y="{h - 14}" font-family="{MONO}" font-size="10" fill="{MU}">more</text>'
            + "</svg>")


def lang_svg(title, sub, items, color):
    w, h = 340, 200
    return frame(w, h, title, sub) + bars(items, 24, 74, w - 48, color) + "</svg>"


def hours_svg(hours):
    w, h = 340, 200
    peak = max(hours) or 1
    top = hours.index(peak)
    x0, base, bw, pitch, maxh = 24, 162, 9, 12.25, 90
    out = []
    for i, n in enumerate(hours):
        bh = max(2, maxh * n / peak)
        out.append(f'<rect class="bar" style="animation-delay:{i * .03:.2f}s" x="{x0 + i * pitch:.1f}" y="{base - bh:.1f}" width="{bw}" height="{bh:.1f}" rx="2" '
                   f'fill="{CU if i == top else CY}" opacity="{1 if i == top else .55}"><title>{n} commits at {i:02d}:00</title></rect>')
    ticks = "".join(f'<text x="{x0 + i * pitch + bw / 2:.1f}" y="{base + 16}" text-anchor="middle" font-family="{MONO}" font-size="10" fill="{MU}">{i:02d}</text>'
                    for i in (0, 6, 12, 18, 23))
    return (frame(w, h, "CLOCK", "commits by hour, IST",
                  ".bar{transform-box:fill-box;transform-origin:bottom;animation:grow .6s ease-out both}@keyframes grow{from{transform:scaleY(0)}}")
            + f'<text x="{w - 24}" y="66" text-anchor="end" font-family="{MONO}" font-size="11" fill="{MU}">peak <tspan fill="{CU}" font-weight="700">{top:02d}:00</tspan></text>'
            + "".join(out) + f'<path d="M{x0} {base + 2} H{w - 24}" stroke="{LINE}"/>' + ticks + "</svg>")


def leetcode_svg(lc):
    w, h = 1000, 200
    solved, totals = lc["solved"], lc["totals"]
    r, cx, cy = 52, 100, 120
    circ = 2 * 3.14159 * r
    share = solved["All"] / max(totals["All"], 1)
    ring = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{EMPTY}" stroke-width="7"/>'
            f'<circle class="arc" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{CU}" stroke-width="7" stroke-linecap="round" '
            f'stroke-dasharray="{max(circ * share, 6):.1f} {circ:.1f}" transform="rotate(-90 {cx} {cy})"/>'
            f'<text x="{cx}" y="{cy + 6}" text-anchor="middle" font-family="{SANS}" font-size="30" font-weight="800" fill="{TX}">{solved["All"]}</text>'
            f'<text x="{cx}" y="{cy + 24}" text-anchor="middle" font-family="{MONO}" font-size="10" fill="{MU}">solved</text>')
    rows = []
    for i, (k, col) in enumerate((("Easy", CY), ("Medium", CU), ("Hard", RED))):
        y = 86 + i * 36
        frac = solved.get(k, 0) / max(totals.get(k, 1), 1)
        rows.append(
            f'<g class="in" style="animation-delay:{.1 + i * .1:.1f}s">'
            f'<text x="190" y="{y}" font-family="{MONO}" font-size="12" font-weight="700" fill="{col}">{k.upper()}</text>'
            f'<text x="430" y="{y}" text-anchor="end" font-family="{MONO}" font-size="12" fill="{TX}">{solved.get(k, 0)}<tspan fill="{MU}"> / {totals.get(k, 0)}</tspan></text>'
            f'<rect x="190" y="{y + 8}" width="240" height="5" rx="2.5" fill="{EMPTY}"/>'
            f'<rect x="190" y="{y + 8}" width="{max(4, 240 * frac):.1f}" height="5" rx="2.5" fill="{col}"/></g>')
    grid = heatmap(lc["days"], 470, 80, 8, 1.6, weeks=53)
    return (frame(w, h, "LEETCODE", f"leetcode.com/u/{LEETCODE_USER}", ".arc{animation:draw 1.2s ease-out both}@keyframes draw{from{stroke-dasharray:0 999}}")
            + f'<text x="{w - 24}" y="34" text-anchor="end" font-family="{MONO}" font-size="12" fill="{MU}">rank <tspan fill="{TX}" font-weight="700">#{lc["rank"]:,}</tspan> · <tspan fill="{TX}" font-weight="700">{lc["active_days"]}</tspan> active days</text>'
            + ring + "".join(rows)
            + f'<path d="M450 70 V180" stroke="{LINE}" stroke-dasharray="3 5"/>'
            + grid + "</svg>")


def pin_svg(r):
    w, h = 400, 150
    desc = r["description"] or "No description."
    wrapped = textwrap.wrap(desc, 50)
    lines = wrapped[:3]
    if len(wrapped) > 3:
        lines[-1] = lines[-1][:47].rstrip() + "…"
    desc_svg = "".join(
        f'<text x="22" y="{64 + i * 18}" font-family="{SANS}" font-size="13" fill="{BODY}">{escape(l)}</text>'
        for i, l in enumerate(lines))
    lang = r["primaryLanguage"] or {"name": "—", "color": MU}
    stars, forks = r["stargazerCount"], r["forkCount"]
    meta = (f'<circle cx="28" cy="{h - 18}" r="5.5" fill="{lang["color"] or MU}"/>'
            f'<text x="40" y="{h - 14}" font-family="{SANS}" font-size="12.5" fill="{BODY}">{escape(lang["name"])}</text>')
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


def star_svg(stars):
    n = short(stars)
    w = 30 + len(n) * 8
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" viewBox="0 0 {w} 20" role="img" aria-label="{n} stars">'
            f'<rect x=".5" y=".5" width="{w - 1}" height="19" rx="4" fill="{EMPTY}" stroke="{LINE}"/>'
            f'<text x="{w / 2:.1f}" y="14" text-anchor="middle" font-family="{MONO}" font-size="11.5" font-weight="700" fill="{CU}">★ {n}</text></svg>')


def main():
    if not TOKEN:
        raise SystemExit("Set GITHUB_TOKEN or GH_TOKEN.")
    out = sys.argv[1] if len(sys.argv) > 1 else "dist"
    os.makedirs(out, exist_ok=True)
    gh, lc, up = fetch_github(), fetch_leetcode(), fetch_upstream()
    gh["metrics"] = [(k, sum(len(r["items"]) for r in up.values()) if v is None else v) for k, v in gh["metrics"]]
    cards = {
        "stats.svg": stats_svg(gh["metrics"]),
        "streak.svg": streak_svg(gh["days"]),
        "activity.svg": activity_svg(gh["days"]),
        "lang-commits.svg": lang_svg("CODE", "commits by language", gh["commit_langs"], CU),
        "lang-repos.svg": lang_svg("REPOS", "repos by language", gh["repo_langs"], CY),
        "hours.svg": hours_svg(gh["hours"]),
        "leetcode.svg": leetcode_svg(lc),
        **{f"pin-{n}.svg": pin_svg(fetch_repo(n)) for n in PINS},
        **{f"stars-{name.replace('/', '__')}.svg": star_svg(r["stars"]) for name, r in up.items()},
    }
    for name, svg in cards.items():
        with open(os.path.join(out, name), "w") as f:
            f.write(svg)
    update_readme(up)
    print(f"wrote {len(cards)} cards to {out}; {len(up)} upstream repos")


if __name__ == "__main__":
    main()
