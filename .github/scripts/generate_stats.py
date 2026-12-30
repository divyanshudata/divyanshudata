#!/usr/bin/env python3
"""Generate dark & light GitHub profile stat SVGs directly from the GitHub API.

Uses only the Python standard library (zero external packages).
- In GitHub Actions, GITHUB_TOKEN is provided automatically and enables exact
  GraphQL queries across all calendar years since account creation.
- Without GITHUB_TOKEN, falls back to the public GitHub REST API and the public
  contributions HTML endpoint so the script can also run locally.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_USERNAME", "divyanshudata").strip()
TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
OUTPUT_DIR = Path(os.environ.get("OUTPUT_DIR", "assets"))

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "card_bg": "#161b22",
        "border": "#30363d",
        "title": "#58a6ff",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "accent": "#35ce8d",
        "accent2": "#a371f7",
        "track": "#21262d",
        "grid": "#21262d",
        "icon": "#58a6ff",
        "ring_bg": "#21262d",
    },
    "light": {
        "bg": "#ffffff",
        "card_bg": "#f6f8fa",
        "border": "#d0d7de",
        "title": "#0969da",
        "text": "#1f2328",
        "muted": "#59636e",
        "accent": "#1a7f37",
        "accent2": "#8250df",
        "track": "#eaeef2",
        "grid": "#e5e9ed",
        "icon": "#0969da",
        "ring_bg": "#eaeef2",
    },
}

LANG_COLORS = {
    "Python": "#3572A5",
    "C++": "#f34b7d",
    "C": "#555555",
    "Java": "#b07219",
    "Kotlin": "#A97BFF",
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Jupyter Notebook": "#DA5B0B",
    "Shell": "#89e051",
    "Dart": "#00B4AB",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "SQL": "#e38c00",
}


def http_get_json(url: str, token: str = "") -> dict | list:
    headers = {
        "User-Agent": f"{USERNAME}-profile-stats-generator",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def graphql(query: str, variables: dict, token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{USERNAME}-profile-stats-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


def compute_streaks(days: list[tuple[dt.date, int]]) -> dict:
    """Compute current and longest streaks from sorted (date, count) pairs."""
    if not days:
        return {
            "total": 0,
            "current": 0,
            "current_start": None,
            "current_end": None,
            "longest": 0,
            "longest_start": None,
            "longest_end": None,
            "first_date": None,
            "last_date": None,
        }

    days_sorted = sorted({d: c for d, c in days}.items())
    total = sum(c for _, c in days_sorted)
    first_date = days_sorted[0][0]
    last_date = days_sorted[-1][0]

    # Longest streak
    longest = 0
    longest_start = longest_end = None
    run = 0
    run_start = None
    prev_date = None
    for d, c in days_sorted:
        if c > 0:
            if prev_date is not None and (d - prev_date).days == 1 and run > 0:
                run += 1
            else:
                run = 1
                run_start = d
            if run >= longest:
                longest = run
                longest_start = run_start
                longest_end = d
        else:
            run = 0
            run_start = None
        prev_date = d

    # Current streak: allow today (UTC) to be 0 if yesterday had a contribution
    today = dt.datetime.now(dt.timezone.utc).date()
    day_map = dict(days_sorted)
    cursor = today
    if day_map.get(cursor, 0) == 0:
        yesterday = today - dt.timedelta(days=1)
        if day_map.get(yesterday, 0) > 0:
            cursor = yesterday
        else:
            return {
                "total": total,
                "current": 0,
                "current_start": today,
                "current_end": today,
                "longest": longest,
                "longest_start": longest_start,
                "longest_end": longest_end,
                "first_date": first_date,
                "last_date": last_date,
            }

    current = 0
    current_end = cursor
    current_start = cursor
    while day_map.get(cursor, 0) > 0:
        current += 1
        current_start = cursor
        cursor -= dt.timedelta(days=1)

    return {
        "total": total,
        "current": current,
        "current_start": current_start,
        "current_end": current_end,
        "longest": longest,
        "longest_start": longest_start,
        "longest_end": longest_end,
        "first_date": first_date,
        "last_date": last_date,
    }


def fetch_via_graphql(username: str, token: str) -> dict:
    user_query = """
    query($login: String!) {
      user(login: $login) {
        name
        login
        createdAt
        followers { totalCount }
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          totalCount
          nodes {
            name
            stargazerCount
            forkCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
        pullRequests(states: [OPEN, CLOSED, MERGED]) { totalCount }
        issues(states: [OPEN, CLOSED]) { totalCount }
        repositoriesContributedTo(first: 1, contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) {
          totalCount
        }
        contributionsCollection {
          totalCommitContributions
          totalPullRequestContributions
          totalIssueContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    data = graphql(user_query, {"login": username}, token)
    u = data["user"]
    created_dt = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    created_date = created_dt.date()
    today = dt.datetime.now(dt.timezone.utc).date()

    # Fetch exact calendar counts for every year since account creation
    all_days_map: dict[dt.date, int] = {}
    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    stars = 0
    forks = 0
    for repo in u["repositories"]["nodes"]:
        stars += repo["stargazerCount"]
        forks += repo["forkCount"]
        for edge in repo["languages"]["edges"]:
            lname = edge["node"]["name"]
            lcolor = edge["node"].get("color") or LANG_COLORS.get(lname, "#8b949e")
            lang_bytes[lname] = lang_bytes.get(lname, 0) + edge["size"]
            lang_colors[lname] = lcolor

    year_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    total_commits_all = 0
    for year in range(created_date.year, today.year + 1):
        start = dt.datetime(year, 1, 1, 0, 0, 0, tzinfo=dt.timezone.utc)
        end = dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc)
        ydata = graphql(
            year_query,
            {
                "login": username,
                "from": start.isoformat(),
                "to": end.isoformat(),
            },
            token,
        )
        cc = ydata["user"]["contributionsCollection"]
        total_commits_all += cc["totalCommitContributions"]
        for week in cc["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:
                d = dt.date.fromisoformat(day["date"])
                if d >= created_date and d <= today:
                    all_days_map[d] = day["contributionCount"]

    # Last 365 days contribution count
    last_year_days = [
        (d, c)
        for d, c in sorted(all_days_map.items())
        if d > today - dt.timedelta(days=365)
    ]
    all_days = sorted(all_days_map.items())
    streak = compute_streaks(all_days)

    return {
        "name": u.get("name") or username,
        "login": u["login"],
        "created_date": created_date,
        "followers": u["followers"]["totalCount"],
        "public_repos": u["repositories"]["totalCount"],
        "stars": stars,
        "forks": forks,
        "commits_1y": u["contributionsCollection"]["totalCommitContributions"],
        "commits_all": max(total_commits_all, u["contributionsCollection"]["totalCommitContributions"]),
        "prs": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "contributed_to": u["repositoriesContributedTo"]["totalCount"],
        "contributions_1y": u["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "contributions_all": streak["total"],
        "languages": lang_bytes,
        "lang_colors": lang_colors,
        "streak": streak,
        "last_35_days": _slice_last_days(all_days, 35, today),
        "last_year_days": last_year_days,
        "source": "github-graphql",
    }


def _fetch_public_contributions_year(username: str, year: int) -> list[tuple[dt.date, int]]:
    """Parse exact daily counts from GitHub's public contributions HTML fragment."""
    url = f"https://github.com/users/{username}/contributions?from={year}-01-01&to={year}-12-31"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        page = resp.read().decode("utf-8", errors="replace")

    # Map td id -> date
    id_to_date = dict(re.findall(r'data-date="(\d{4}-\d{2}-\d{2})"[^>]*id="(contribution-day-component-[^"]+)"', page))
    if not id_to_date:
        id_to_date = {
            cid: date_str
            for cid, date_str in re.findall(
                r'id="(contribution-day-component-[^"]+)"[^>]*data-date="(\d{4}-\d{2}-\d{2})"',
                page,
            )
        }
    else:
        id_to_date = {cid: date_str for date_str, cid in id_to_date.items()}

    # Tooltips contain exact counts: "3 contributions on January 22nd." or "No contributions on ..."
    tooltips = re.findall(r'for="(contribution-day-component-[^"]+)"[^>]*>(.*?)</tool-tip>', page, re.S)
    result: list[tuple[dt.date, int]] = []
    for cid, text in tooltips:
        d_str = id_to_date.get(cid)
        if not d_str:
            continue
        clean = re.sub(r"<[^>]+>", "", text).strip()
        if clean.lower().startswith("no contribution"):
            count = 0
        else:
            m = re.match(r"(\d[\d,]*)\s+contribution", clean)
            count = int(m.group(1).replace(",", "")) if m else 0
        result.append((dt.date.fromisoformat(d_str), count))
    return result


def _slice_last_days(days: list[tuple[dt.date, int]], n: int, today: dt.date) -> list[tuple[dt.date, int]]:
    dmap = dict(days)
    start = today - dt.timedelta(days=n - 1)
    return [(start + dt.timedelta(days=i), dmap.get(start + dt.timedelta(days=i), 0)) for i in range(n)]


def fetch_via_rest_fallback(username: str) -> dict:
    user = http_get_json(f"https://api.github.com/users/{username}")
    repos = http_get_json(f"https://api.github.com/users/{username}/repos?per_page=100&type=owner")
    created_date = dt.datetime.fromisoformat(user["created_at"].replace("Z", "+00:00")).date()
    today = dt.datetime.now(dt.timezone.utc).date()

    lang_bytes: dict[str, int] = {}
    stars = 0
    forks = 0
    for r in repos:
        if r.get("fork"):
            continue
        stars += r.get("stargazers_count", 0)
        forks += r.get("forks_count", 0)
        try:
            ldata = http_get_json(r["languages_url"])
            if isinstance(ldata, dict):
                for lname, bcount in ldata.items():
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + int(bcount)
        except Exception:
            pass

    all_days_map: dict[dt.date, int] = {}
    for year in range(created_date.year, today.year + 1):
        try:
            for d, c in _fetch_public_contributions_year(username, year):
                if created_date <= d <= today:
                    all_days_map[d] = c
        except Exception:
            pass

    # PRs and issues via public search API
    prs = 0
    issues = 0
    try:
        pr_res = http_get_json(f"https://api.github.com/search/issues?q=author:{username}+type:pr&per_page=1")
        prs = int(pr_res.get("total_count", 0))
    except Exception:
        pass
    try:
        iss_res = http_get_json(f"https://api.github.com/search/issues?q=author:{username}+type:issue&per_page=1")
        issues = int(iss_res.get("total_count", 0))
    except Exception:
        pass

    all_days = sorted(all_days_map.items())
    streak = compute_streaks(all_days)
    last_year_days = [(d, c) for d, c in all_days if d > today - dt.timedelta(days=365)]
    contribs_1y = sum(c for _, c in last_year_days)

    return {
        "name": user.get("name") or username,
        "login": user["login"],
        "created_date": created_date,
        "followers": int(user.get("followers", 0)),
        "public_repos": int(user.get("public_repos", 0)),
        "stars": stars,
        "forks": forks,
        "commits_1y": None,
        "commits_all": None,
        "prs": prs,
        "issues": issues,
        "contributed_to": None,
        "contributions_1y": contribs_1y,
        "contributions_all": streak["total"],
        "languages": lang_bytes,
        "lang_colors": {},
        "streak": streak,
        "last_35_days": _slice_last_days(all_days, 35, today),
        "last_year_days": last_year_days,
        "source": "github-rest-fallback",
    }


def fmt_date(d: dt.date | None, with_year: bool = False) -> str:
    if d is None:
        return "—"
    return d.strftime("%b %-d, %Y") if sys.platform != "win32" else (
        f"{d.strftime('%b')} {d.day}, {d.year}" if with_year else f"{d.strftime('%b')} {d.day}"
    )


def fmt_range(start: dt.date | None, end: dt.date | None) -> str:
    if start is None or end is None:
        return "—"
    if start == end:
        return f"{start.strftime('%b')} {start.day}, {start.year}"
    if start.year == end.year:
        return f"{start.strftime('%b')} {start.day} – {end.strftime('%b')} {end.day}, {end.year}"
    return f"{start.strftime('%b')} {start.day}, {start.year} – {end.strftime('%b')} {end.day}, {end.year}"


def fmt_num(n: int) -> str:
    return f"{n:,}"


def render_stats_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 495, 200
    rows = [
        ("Total Stars", fmt_num(stats["stars"]), "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"),
    ]
    if stats["commits_all"] is not None:
        rows.append(("Commits (all-time)", fmt_num(stats["commits_all"]), "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"))
    else:
        rows.append(("Contributions (1y)", fmt_num(stats["contributions_1y"]), "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z"))
    rows.extend([
        ("Pull Requests", fmt_num(stats["prs"]), "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354ZM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm0 9.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5Zm8.25.75a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"),
        ("Issues", fmt_num(stats["issues"]), "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z"),
        ("Public Repos", fmt_num(stats["public_repos"]), "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z"),
        ("Followers", fmt_num(stats["followers"]), "M2 5.5a3.5 3.5 0 1 1 5.898 2.549 5.508 5.508 0 0 1 3.034 4.084.75.75 0 1 1-1.482.235 4 4 0 0 0-7.9 0 .75.75 0 0 1-1.482-.236A5.507 5.507 0 0 1 3.102 8.05 3.493 3.493 0 0 1 2 5.5ZM11 4a3.001 3.001 0 0 1 2.22 5.018 5.01 5.01 0 0 1 2.56 3.012.749.749 0 0 1-.885.954.752.752 0 0 1-.549-.514 3.507 3.507 0 0 0-2.522-2.372.75.75 0 0 1-.574-.73v-.352a.75.75 0 0 1 .416-.672A1.5 1.5 0 0 0 11 5.5.75.75 0 0 1 11 4Zm-5.5-.5a2 2 0 1 0-.001 3.999A2 2 0 0 0 5.5 3.5Z"),
    ])

    row_svg = []
    y = 66
    for label, val, path_d in rows:
        row_svg.append(
            f'<g transform="translate(24, {y})">'
            f'<svg x="0" y="-12" width="15" height="15" viewBox="0 0 16 16" fill="{t["icon"]}">'
            f'<path d="{path_d}"/></svg>'
            f'<text x="24" y="0" class="label">{html.escape(label)}</text>'
            f'<text x="275" y="0" class="val" text-anchor="end">{html.escape(val)}</text>'
            f'</g>'
        )
        y += 22

    # Right-side ring: real all-time contributions
    cx, cy, r = 408, 112, 46
    circ = 2 * math.pi * r
    pct = min(1.0, stats["contributions_all"] / max(100, ((stats["contributions_all"] // 100) + 1) * 100))
    dash = circ * max(0.08, pct)

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{html.escape(stats['name'])}'s GitHub Stats">
  <style>
    .title {{ font: 600 16px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["title"]}; }}
    .sub {{ font: 400 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
    .label {{ font: 500 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .val {{ font: 700 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .ring-num {{ font: 700 22px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .ring-lbl {{ font: 500 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{t["card_bg"]}" stroke="{t["border"]}"/>
  <text x="24" y="34" class="title">{html.escape(stats["name"])}&apos;s GitHub Stats</text>
  <text x="{w-24}" y="34" class="sub" text-anchor="end">@{html.escape(stats["login"])}</text>
  <line x1="24" y1="45" x2="{w-24}" y2="45" stroke="{t["border"]}" stroke-width="1"/>
  {"".join(row_svg)}
  <line x1="322" y1="60" x2="322" y2="176" stroke="{t["border"]}" stroke-width="1"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="{t["ring_bg"]}" stroke-width="7" fill="none"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" stroke="{t["accent"]}" stroke-width="7" fill="none"
          stroke-linecap="round" stroke-dasharray="{dash:.1f} {circ:.1f}"
          transform="rotate(-90 {cx} {cy})"/>
  <text x="{cx}" y="{cy + 4}" class="ring-num" text-anchor="middle">{fmt_num(stats["contributions_all"])}</text>
  <text x="{cx}" y="{cy + 20}" class="ring-lbl" text-anchor="middle">CONTRIBUTIONS</text>
  <text x="{cx}" y="178" class="sub" text-anchor="middle">Since {stats["created_date"].strftime("%b %Y")}</text>
</svg>
'''


def render_top_langs_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 350, 200
    langs = stats["languages"]
    total = sum(langs.values()) or 1
    top = sorted(langs.items(), key=lambda kv: kv[1], reverse=True)[:8]

    bar_x, bar_y, bar_w, bar_h = 24, 58, w - 48, 10
    segs = []
    cx = bar_x
    for idx, (lname, bcount) in enumerate(top):
        color = stats["lang_colors"].get(lname) or LANG_COLORS.get(lname, "#8b949e")
        sw = (bcount / total) * bar_w
        if idx == len(top) - 1:
            sw = (bar_x + bar_w) - cx
        segs.append(f'<rect x="{cx:.2f}" y="{bar_y}" width="{max(sw, 0):.2f}" height="{bar_h}" fill="{color}"/>')
        cx += sw

    items = []
    for i, (lname, bcount) in enumerate(top):
        pct = (bcount / total) * 100
        color = stats["lang_colors"].get(lname) or LANG_COLORS.get(lname, "#8b949e")
        col = i % 2
        row = i // 2
        ix = 24 + col * 158
        iy = 96 + row * 24
        display_name = lname if len(lname) <= 13 else lname[:12] + "…"
        items.append(
            f'<g transform="translate({ix}, {iy})">'
            f'<circle cx="5" cy="-4" r="5" fill="{color}"/>'
            f'<text x="15" y="0" class="lang">{html.escape(display_name)}</text>'
            f'<text x="142" y="0" class="pct" text-anchor="end">{pct:.1f}%</text>'
            f'</g>'
        )

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Top Languages by Bytes">
  <defs>
    <clipPath id="bar-clip-{theme_name}">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font: 600 16px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["title"]}; }}
    .sub {{ font: 400 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
    .lang {{ font: 500 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .pct {{ font: 500 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{t["card_bg"]}" stroke="{t["border"]}"/>
  <text x="24" y="34" class="title">Most Used Languages</text>
  <text x="{w-24}" y="34" class="sub" text-anchor="end">By code bytes</text>
  <line x1="24" y1="45" x2="{w-24}" y2="45" stroke="{t["border"]}" stroke-width="1"/>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5" fill="{t["track"]}"/>
  <g clip-path="url(#bar-clip-{theme_name})">
    {"".join(segs)}
  </g>
  {"".join(items)}
</svg>
'''


def render_streak_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 680, 175
    st = stats["streak"]
    created_label = f"{stats['created_date'].strftime('%b')} {stats['created_date'].day}, {stats['created_date'].year} – Present"
    longest_range = fmt_range(st["longest_start"], st["longest_end"]) if st["longest"] > 0 else "—"
    current_range = (
        fmt_range(st["current_start"], st["current_end"])
        if st["current"] > 0
        else f"{dt.datetime.now(dt.timezone.utc).strftime('%b')} {dt.datetime.now(dt.timezone.utc).day}"
    )
    ring_color = t["accent"] if st["current"] > 0 else t["title"]

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="GitHub Contribution Streak">
  <style>
    .num {{ font: 700 32px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .num-mid {{ font: 700 28px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .lbl {{ font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
    .lbl-mid {{ font: 600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {ring_color}; }}
    .date {{ font: 400 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
    .unit {{ font: 500 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{t["card_bg"]}" stroke="{t["border"]}"/>

  <!-- Left: Total Contributions -->
  <text x="113" y="76" class="num" text-anchor="middle">{fmt_num(st["total"])}</text>
  <text x="113" y="106" class="lbl" text-anchor="middle">Total Contributions</text>
  <text x="113" y="128" class="date" text-anchor="middle">{html.escape(created_label)}</text>

  <line x1="226" y1="28" x2="226" y2="{h-28}" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Center: Current Streak -->
  <circle cx="340" cy="68" r="38" stroke="{ring_color}" stroke-width="4.5" fill="none"/>
  <text x="340" y="73" class="num-mid" text-anchor="middle">{st["current"]}</text>
  <text x="340" y="89" class="unit" text-anchor="middle">{"day" if st["current"] == 1 else "days"}</text>
  <text x="340" y="130" class="lbl-mid" text-anchor="middle">Current Streak</text>
  <text x="340" y="150" class="date" text-anchor="middle">{html.escape(current_range)}</text>

  <line x1="454" y1="28" x2="454" y2="{h-28}" stroke="{t["border"]}" stroke-width="1"/>

  <!-- Right: Longest Streak -->
  <text x="567" y="76" class="num" text-anchor="middle">{st["longest"]}</text>
  <text x="567" y="106" class="lbl" text-anchor="middle">Longest Streak</text>
  <text x="567" y="128" class="date" text-anchor="middle">{html.escape(longest_range)}</text>
</svg>
'''


def render_activity_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 840, 240
    today = dt.datetime.now(dt.timezone.utc).date()

    # Build last 12 calendar months (inclusive of current month)
    months: list[tuple[int, int]] = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()

    month_totals: dict[tuple[int, int], int] = {ym: 0 for ym in months}
    for d, c in stats["last_year_days"]:
        ym = (d.year, d.month)
        if ym in month_totals:
            month_totals[ym] += c

    series = [(ym, month_totals[ym]) for ym in months]
    total_12m = sum(v for _, v in series)
    active_months = sum(1 for _, v in series if v > 0)
    max_v = max((v for _, v in series), default=0)
    step_sz = max(5, int(math.ceil(max(max_v, 4) / 4 / 5) * 5))
    y_max = step_sz * 4

    pad_l, pad_r, pad_t, pad_b = 48, 28, 62, 42
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    slot_w = plot_w / len(series)
    bar_w = min(38.0, slot_w * 0.62)

    grid_svg = []
    for step in range(5):
        val = step_sz * step
        gy = pad_t + plot_h - (step / 4) * plot_h
        grid_svg.append(
            f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w - pad_r}" y2="{gy:.1f}" stroke="{t["grid"]}" stroke-width="1"/>'
            f'<text x="{pad_l - 10}" y="{gy + 4:.1f}" class="axis" text-anchor="end">{val}</text>'
        )

    bars_svg = []
    labels_svg = []
    line_pts = []
    for i, ((yr, mo), val) in enumerate(series):
        cx = pad_l + (i + 0.5) * slot_w
        bx = cx - bar_w / 2
        bh = (val / y_max) * plot_h if y_max else 0.0
        by = pad_t + plot_h - bh
        month_lbl = dt.date(yr, mo, 1).strftime("%b")
        if val > 0:
            bars_svg.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{max(bh, 3.0):.1f}" rx="4" fill="url(#bar-grad-{theme_name})">'
                f'<title>{month_lbl} {yr}: {val} contribution{"s" if val != 1 else ""}</title></rect>'
                f'<text x="{cx:.1f}" y="{by - 6:.1f}" class="val-lbl" text-anchor="middle">{val}</text>'
            )
        else:
            bars_svg.append(
                f'<rect x="{bx:.1f}" y="{pad_t + plot_h - 2:.1f}" width="{bar_w:.1f}" height="2" rx="1" fill="{t["track"]}"/>'
            )
        labels_svg.append(f'<text x="{cx:.1f}" y="{h - 16}" class="axis" text-anchor="middle">{month_lbl}</text>')
        line_pts.append((cx, by))

    line_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in line_pts)

    return f'''<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Contribution Activity (Last 12 Months)">
  <defs>
    <linearGradient id="bar-grad-{theme_name}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t["accent"]}" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="{t["title"]}" stop-opacity="0.78"/>
    </linearGradient>
  </defs>
  <style>
    .title {{ font: 600 16px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["title"]}; }}
    .sub {{ font: 400 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
    .axis {{ font: 400 10.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["muted"]}; }}
    .val-lbl {{ font: 600 10.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; fill: {t["text"]}; }}
  </style>
  <rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="10" fill="{t["card_bg"]}" stroke="{t["border"]}"/>
  <text x="24" y="32" class="title">Contribution Activity</text>
  <text x="{w-24}" y="32" class="sub" text-anchor="end">Last 12 months · {fmt_num(total_12m)} contributions · {active_months} active {"month" if active_months == 1 else "months"}</text>
  <line x1="24" y1="44" x2="{w-24}" y2="44" stroke="{t["border"]}" stroke-width="1"/>
  {"".join(grid_svg)}
  {"".join(bars_svg)}
  <path d="{line_d}" fill="none" stroke="{t["title"]}" stroke-width="1.5" stroke-opacity="0.35" stroke-dasharray="3 3"/>
  {"".join(labels_svg)}
</svg>
'''


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stats = None
    if TOKEN:
        try:
            stats = fetch_via_graphql(USERNAME, TOKEN)
        except Exception as exc:
            print(f"GraphQL fetch failed ({exc}); falling back to REST API.", file=sys.stderr)
    if stats is None:
        stats = fetch_via_rest_fallback(USERNAME)

    print(
        f"Fetched stats for @{stats['login']} via {stats['source']}: "
        f"repos={stats['public_repos']}, stars={stats['stars']}, "
        f"contribs_all={stats['contributions_all']}, contribs_1y={stats['contributions_1y']}, "
        f"prs={stats['prs']}, issues={stats['issues']}, "
        f"streak={stats['streak']['current']}d (longest {stats['streak']['longest']}d)"
    )

    for theme_name in ("dark", "light"):
        (OUTPUT_DIR / f"stats-{theme_name}.svg").write_text(
            render_stats_svg(stats, theme_name), encoding="utf-8"
        )
        (OUTPUT_DIR / f"top-langs-{theme_name}.svg").write_text(
            render_top_langs_svg(stats, theme_name), encoding="utf-8"
        )
        (OUTPUT_DIR / f"streak-{theme_name}.svg").write_text(
            render_streak_svg(stats, theme_name), encoding="utf-8"
        )
        (OUTPUT_DIR / f"activity-{theme_name}.svg").write_text(
            render_activity_svg(stats, theme_name), encoding="utf-8"
        )

    print(f"Wrote 8 SVG assets to {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
