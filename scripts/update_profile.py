"""Redraws the name artwork and the latest work line from GitHub activity.

The name is cut into 100 strips, one per day. Active days are coloured and move.
Needs GITHUB_TOKEN. Uses only the Python standard library.
"""
import datetime as dt
import json
import math
import os
import pathlib
import re
import urllib.request

USER, PROJECT, DAYS = "pardeep-k", "plyra-ui", 100
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ROOT = pathlib.Path(__file__).resolve().parent.parent
GLYPHS = json.loads((ROOT / "scripts/glyphs.json").read_text())
LEFT, RIGHT, STEP = 20, 1180, 1160 / DAYS
THEMES = {
    "light": dict(ink="#14161a", sub="#59636e", hot="#d9480f", dot="#d1d9e0"),
    "dark": dict(ink="#e6e9ef", sub="#8d96a0", hot="#ff8a5c", dot="#30363d"),
}


def api(path, body=None):
    request = urllib.request.Request(
        "https://api.github.com/" + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch(today):
    query = "query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"
    result = api("graphql", {"query": query, "variables": {"u": USER}})
    if result.get("errors"):
        raise SystemExit(f"GitHub returned an error: {result['errors']}")
    weeks = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    counts = {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}
    since = (today - dt.timedelta(DAYS)).isoformat() + "T00:00:00Z"
    recent = api(f"repos/{USER}/{PROJECT}/commits?since={since}&per_page=100")
    pushed = {}
    for item in recent:
        day = dt.datetime.fromisoformat(item["commit"]["author"]["date"].replace("Z", "+00:00")).astimezone(IST).date().isoformat()
        pushed[day] = pushed.get(day, 0) + 1
    for day, count in pushed.items():
        counts[day] = max(counts.get(day, 0), count)
    return counts, (api(f"repos/{USER}/{PROJECT}/commits?per_page=1") or [None])[0]


def label(text, x, colour, end=False):
    if end:
        x -= sum(GLYPHS["glyphs"][c][1] for c in text)
    out = ""
    for c in text:
        path, width = GLYPHS["glyphs"][c]
        out += f'<path fill="{colour}" transform="translate({x:.1f} 314)" d="{path}"/>'
        x += width
    return out


def draw(values, today, theme):
    c = THEMES[theme]
    calm, clips, moving, dots, i = "", "", "", "", 0
    while i < DAYS:
        if values[i]:
            i += 1
            continue
        j = i
        while j < DAYS and not values[j]:
            j += 1
        start = LEFT + i * STEP if i else 0
        stop = LEFT + j * STEP - 1.2 if j < DAYS else 1200
        calm += f'<rect x="{start:.2f}" y="0" width="{stop - start:.2f}" height="240"/>'
        i = j
    peak = math.sqrt(max(values) or 1)
    for i, value in enumerate(values):
        x = LEFT + (i + 0.5) * STEP
        if value:
            clips += f'<clipPath id="c{i}"><rect x="{LEFT + i * STEP:.2f}" y="0" width="{STEP - 1.2:.2f}" height="240"/></clipPath>'
            reach = 5 + 13 * math.sqrt(value) / peak
            moving += f'<g clip-path="url(#c{i})"><use class="s" href="#n" color="{c["hot"]}" style="--a:{reach:.0f};animation-delay:{i * 0.13 - 14:.2f}s"/></g>'
        if i < DAYS - 1:
            dots += f'<circle cx="{x:.1f}" cy="268" r="{3.6 if value else 2}" fill="{c["hot"] if value else c["dot"]}"/>'
    x = RIGHT - STEP / 2
    end = f'<circle class="p" cx="{x:.1f}" cy="268" r="6" fill="{c["hot"]}"/><circle cx="{x:.1f}" cy="268" r="6" fill="{c["hot"]}"/>'
    name = lambda d: f"{d.day} {d:%b}"
    css = (
        ".s{animation:m 6s ease-in-out infinite}"
        "@keyframes m{0%,100%{transform:translateY(calc(var(--a)*-1px))}50%{transform:translateY(calc(var(--a)*1px))}}"
        f".p{{animation:p 2.5s ease-out infinite;transform-origin:{x:.1f}px 268px}}"
        "@keyframes p{from{transform:scale(1);opacity:.7}to{transform:scale(3.2);opacity:0}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
    )
    title = f"Pardeep Kumar. The name is cut into {DAYS} strips, one per day. The {sum(v > 0 for v in values)} active days are orange and moving."
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 338" width="1200" height="338" role="img"><title>{title}</title><style>{css}</style>'
        f'<defs><path id="n" fill="currentColor" d="{GLYPHS["name"]}"/><clipPath id="calm">{calm}</clipPath>{clips}</defs>'
        f'<g clip-path="url(#calm)"><use href="#n" color="{c["ink"]}"/></g>{moving}{dots}{end}'
        f'{label(name(today - dt.timedelta(DAYS - 1)), LEFT, c["sub"])}{label(name(today), RIGHT, c["hot"], True)}'
        f'<path fill="{c["sub"]}" d="{GLYPHS["caption"]}"/></svg>\n'
    )


def latest_line(commit):
    message = re.sub(r"([\\`*_\[\]<>|#@])", r"\\\1", commit["commit"]["message"].splitlines()[0][:100])
    date = dt.datetime.fromisoformat(commit["commit"]["author"]["date"].replace("Z", "+00:00")).astimezone(IST)
    return f"**Latest change:** [{message}]({commit['html_url']}) on {date.day} {date:%B %Y}"


def main():
    today = dt.datetime.now(IST).date()
    counts, commit = fetch(today)
    values = [counts.get((today - dt.timedelta(DAYS - 1 - i)).isoformat(), 0) for i in range(DAYS)]
    for theme in THEMES:
        (ROOT / f"assets/live-{theme}.svg").write_text(draw(values, today, theme))
    if commit:
        readme = ROOT / "README.md"
        line = latest_line(commit)
        text = re.sub(r"(<!-- latest:start -->\n).*?(\n<!-- latest:end -->)", lambda m: m[1] + line + m[2], readme.read_text(), flags=re.S)
        readme.write_text(text)
    print(f"{sum(v > 0 for v in values)} active days of {DAYS}")


if __name__ == "__main__":
    main()
