"""Render public GitHub profile statistics as local SVG files."""
import collections
import datetime
import html
import json
import os
import pathlib
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount } }
      }
    }
    repositories(first: 100, after: $cursor, ownerAffiliations: OWNER,
                 privacy: PUBLIC, isFork: false) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes { stargazerCount primaryLanguage { name } }
    }
  }
}
"""

def fetch_page(cursor):
    body = json.dumps({"query": QUERY, "variables": {
        "login": os.environ.get("PROFILE_USER", "zeeshan2alam"), "cursor": cursor
    }}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Content-Type": "application/json", "User-Agent": "profile-dashboard"
    })
    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError("GitHub GraphQL request failed: " + str(result.get("errors", [])))
    return result["data"]["user"]

def esc(value):
    return html.escape(str(value), quote=True)

def frame(width, height, body, title):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img">
<title>{esc(title)}</title>
<defs><linearGradient id="accent"><stop stop-color="#30d5ff"/><stop offset=".5" stop-color="#a970ff"/><stop offset="1" stop-color="#ff5caa"/></linearGradient></defs>
<rect x="1" y="1" width="{width-2}" height="{height-2}" rx="16" fill="#101422" stroke="#37304f"/>
<g font-family="Segoe UI,Arial,sans-serif">{body}</g></svg>'''


def render_snake(calendar):
    import math
    weeks = calendar["weeks"]
    step = 12
    width = max(702, 48 + len(weeks) * step)
    points = []
    for col in range(len(weeks)):
        rows = range(7) if col % 2 == 0 else range(6, -1, -1)
        points.extend((28 + col * step, 76 + row * step) for row in rows)
    if len(points) < 2:
        return
    distance = [0.0]
    for a, b in zip(points, points[1:]):
        distance.append(distance[-1] + math.hypot(b[0]-a[0], b[1]-a[1]))
    total = distance[-1]
    path = "M" + " L".join(f"{x} {y}" for x, y in points)
    colors = ["#25263b", "#4d3385", "#7645c5", "#a970ff", "#40e4ec"]
    maximum = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0)
    body = '<text x="24" y="33" fill="#c49aff" font-size="20" font-weight="700">Contribution Snake</text>'
    body += '<text x="24" y="53" fill="#aebbd2" font-size="13">A journey through the last year of contributions</text>'
    for col, week in enumerate(weeks):
        for day in week["contributionDays"]:
            row = day["weekday"]
            count = day["contributionCount"]
            level = 0 if not count else min(4, 1 + (count-1)*4//max(1, maximum))
            x, y = 24 + col*step, 72 + row*step
            animation = ""
            if count:
                index = col*7 + (row if col % 2 == 0 else 6-row)
                t = max(.001, min(.995, distance[index]/total))
                animation = f'<animate attributeName="fill" values="{colors[level]};{colors[level]};{colors[0]};{colors[0]}" keyTimes="0;{t:.5f};{t+.003:.5f};1" dur="28s" repeatCount="indefinite"/>'
            body += f'<rect x="{x}" y="{y}" width="8" height="8" rx="2" fill="{colors[level]}"><title>{esc(day["date"])}: {count} contributions</title>{animation}</rect>'
    body += f'<path d="{path}" fill="none" stroke="#ff54ac" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="32 {total+40:.2f}" stroke-dashoffset="32"><animate attributeName="stroke-dashoffset" from="32" to="-{total:.2f}" dur="28s" repeatCount="indefinite"/></path>'
    body += f'<circle r="5" fill="#ff9ed1" stroke="#ff54ac" stroke-width="1"><animateMotion path="{path}" dur="28s" calcMode="paced" repeatCount="indefinite"/></circle>'
    body += '<text x="24" y="177" fill="#aebbd2" font-size="12">GitHub contributions · animated</text>'
    (ROOT / "snake.svg").write_text(frame(width, 194, body, "Animated contribution snake"), encoding="utf-8")

def main():
    user = fetch_page(None)
    calendar = user["contributionsCollection"]["contributionCalendar"]
    render_snake(calendar)
    repos = user["repositories"]
    nodes = list(repos["nodes"])
    while repos["pageInfo"]["hasNextPage"]:
        page = fetch_page(repos["pageInfo"]["endCursor"])
        repos = page["repositories"]
        nodes.extend(repos["nodes"])
    languages = collections.Counter(n["primaryLanguage"]["name"] for n in nodes if n["primaryLanguage"])
    stars = sum(n["stargazerCount"] for n in nodes)
    body = '<text x="24" y="35" fill="#c49aff" font-size="21" font-weight="700">GitHub Dashboard</text>'
    for x, label, value in [(24, "Public repositories", len(nodes)), (250, "Public stars", stars), (470, "Year contributions", calendar["totalContributions"])]:
        body += f'<rect x="{x}" y="52" width="208" height="75" rx="10" fill="#1b2033"/><text x="{x+14}" y="77" fill="#aebbd2" font-size="13">{label}</text><text x="{x+14}" y="111" fill="url(#accent)" font-size="29" font-weight="700">{value}</text>'
    body += '<text x="24" y="161" fill="#e4ddff" font-size="17" font-weight="600">Languages by public repository count</text>'
    colors = ["#38d5ff", "#a970ff", "#ff5caa", "#ffb454", "#63e6a5", "#8499ff"]
    total = sum(languages.values()) or 1
    offset = 24.0
    for i, (name, count) in enumerate(languages.most_common(6)):
        size = 654 * count / total
        body += f'<rect x="{offset:.2f}" y="175" width="{size:.2f}" height="10" fill="{colors[i]}"/>'
        offset += size
        x, y = 24 + (i % 3)*220, 209 + (i//3)*24
        body += f'<circle cx="{x+5}" cy="{y-4}" r="5" fill="{colors[i]}"/><text x="{x+16}" y="{y}" fill="#cbd5e8" font-size="13">{esc(name)} · {count}</text>'
    (ROOT / "dashboard.svg").write_text(frame(702, 251, body, "Public GitHub statistics"), encoding="utf-8")
    weeks = calendar["weeks"]
    step = 12
    width = max(702, 48 + len(weeks)*step)
    body = f'<text x="24" y="34" fill="#c49aff" font-size="20" font-weight="700">Contribution Activity</text><text x="24" y="55" fill="#aebbd2" font-size="13">{calendar["totalContributions"]} contributions in the last year</text>'
    palette = ["#25263b", "#4d3385", "#7645c5", "#a970ff", "#40e4ec"]
    maximum = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0)
    for i, week in enumerate(weeks):
        for day in week["contributionDays"]:
            count = day["contributionCount"]
            level = 0 if not count else min(4, 1 + (count-1)*4//max(1, maximum))
            x, y = 24 + i*step, 72 + day["weekday"]*step
            body += f'<rect x="{x}" y="{y}" width="9" height="9" rx="2" fill="{palette[level]}"><title>{esc(day["date"])}: {count} contributions</title></rect>'
    body += '<text x="24" y="178" fill="#aebbd2" font-size="12">Less</text>'
    for i, color in enumerate(palette):
        body += f'<rect x="{56+i*13}" y="169" width="9" height="9" rx="2" fill="{color}"/>'
    body += '<text x="124" y="178" fill="#aebbd2" font-size="12">More</text>'
    (ROOT / "activity.svg").write_text(frame(width, 194, body, "GitHub contribution calendar"), encoding="utf-8")

if __name__ == "__main__":
    main()
