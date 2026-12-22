"""Draws the last year of GitHub activity as an animated SVG in the style of my portfolio.

Usage: python scripts/draw_commits.py <output folder>
Needs GITHUB_TOKEN and GITHUB_LOGIN in the environment.
"""

import datetime
import json
import os
import pathlib
import sys
import urllib.request

HERE = pathlib.Path(__file__).parent
GLYPHS = json.loads((HERE / "glyphs.json").read_text())
CAR = (HERE / "car.svg").read_text()
FOOTBALL = (HERE / "football.svg").read_text()

BACKGROUND, TRACK, YELLOW, PINK = "#0f2027", "#0a161b", "#f6e05e", "#ff6b9d"
LEVELS = {
    "NONE": "#1a333f",
    "FIRST_QUARTILE": "#17616d",
    "SECOND_QUARTILE": "#1c9fac",
    "THIRD_QUARTILE": "#22e0ee",
    "FOURTH_QUARTILE": YELLOW,
}

WIDTH, HEIGHT = 900, 330
LEFT, TOP, STEP, CELL = 42, 112, 15.45, 12.5
LAP_SECONDS = 9
CAR_START, CAR_END = -240, WIDTH + 140

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date weekday contributionCount contributionLevel } }
      }
    }
  }
}
"""


def fetch_calendar(login, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise SystemExit(f"GitHub returned an error: {result['errors']}")
    return result["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def text(font, content, size, x, y, fill, anchor="start"):
    """Text as shapes, because GitHub does not load custom fonts inside images."""
    scale = size / 100
    width = sum(GLYPHS[font][letter][0] for letter in content) * scale
    x -= width if anchor == "end" else 0
    paths, offset = "", 0
    for letter in content:
        advance, outline = GLYPHS[font][letter]
        if outline:
            paths += f'<path transform="translate({offset:.1f} 0)" d="{outline}"/>'
        offset += advance
    return f'<g transform="translate({x:.1f} {y}) scale({scale})" fill="{fill}">{paths}</g>', width


def draw(calendar, animated):
    weeks = calendar["weeks"][-53:]
    total = calendar["totalContributions"]
    ground = HEIGHT - 16
    speed = (CAR_END - CAR_START) / LAP_SECONDS

    heading, heading_width = text("marker", f"{total:,}", 52, LEFT, 66, YELLOW)
    noun = "contribution" if total == 1 else "contributions"
    label, _ = text("caveat", f"{noun} in the last year", 32, LEFT + heading_width + 14, 64, "#ffffff")
    body = heading + label

    # Legend
    more, more_width = text("caveat", "More", 22, WIDTH - LEFT, 64, "#c9d3d6", "end")
    x = WIDTH - LEFT - more_width - 8 - len(LEVELS) * STEP
    body += more + "".join(
        f'<rect x="{x + i * STEP:.1f}" y="52" width="{CELL}" height="{CELL}" rx="3" fill="{color}"/>'
        for i, color in enumerate(LEVELS.values())
    )
    body += text("caveat", "Less", 22, x - 8, 64, "#c9d3d6", "end")[0]

    last_month, last_x = None, -100
    for index, week in enumerate(weeks):
        column = LEFT + index * STEP
        first_day = datetime.date.fromisoformat(week["contributionDays"][0]["date"])
        if first_day.month != last_month:
            if last_month is not None and column - last_x > 40 and index < len(weeks) - 1:
                body += text("caveat", first_day.strftime("%b"), 21, column, TOP - 10, "#c9d3d6")[0]
                last_x = column
            last_month = first_day.month

        cells = "".join(
            f'<rect x="{column:.1f}" y="{TOP + day["weekday"] * STEP:.1f}" width="{CELL}" height="{CELL}" rx="3" '
            f'fill="{LEVELS[day["contributionLevel"]]}"/>'
            for day in week["contributionDays"]
        )
        # Each week hops when the car is right below it.
        delay = (column - CAR_START) / speed
        body += f'<g class="week" style="animation-delay:{delay - LAP_SECONDS:.2f}s">{cells}</g>'

    kerb = "".join(
        f'<rect x="{i * 24}" y="{HEIGHT - 44}" width="24" height="6" fill="{PINK if i % 2 else "#ffffff"}"/>'
        for i in range(WIDTH // 24 + 1)
    )
    body += f'<rect y="{HEIGHT - 44}" width="{WIDTH}" height="44" fill="{TRACK}"/>{kerb}'
    body += (
        f'<g class="car"><g transform="translate(130 -15)"><g class="bounce"><g class="roll">{FOOTBALL}</g></g></g>'
        f"{CAR}</g>"
    )

    css = f".car{{transform:translate(200px,{ground}px)}}"
    if animated:
        css += (
            f".car{{animation:drive {LAP_SECONDS}s linear infinite}}"
            f"@keyframes drive{{from{{transform:translate({CAR_START}px,{ground}px)}}to{{transform:translate({CAR_END}px,{ground}px)}}}}"
            f".week{{animation:hop {LAP_SECONDS}s ease-out infinite}}"
            "@keyframes hop{0%{transform:none}2.5%{transform:translateY(-11px)}6%,100%{transform:none}}"
            ".spin,.roll{animation:turn .35s linear infinite}.roll{animation-duration:.8s}"
            "@keyframes turn{to{transform:rotate(360deg)}}"
            ".bounce{animation:bounce .45s cubic-bezier(.3,.6,.6,1) infinite alternate}"
            "@keyframes bounce{to{transform:translateY(-22px)}}"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}" role="img">'
        f"<title>{total:,} {noun} in the last year</title><style>{css}</style>"
        f'<defs><clipPath id="card"><rect width="{WIDTH}" height="{HEIGHT}" rx="24"/></clipPath></defs>'
        f'<g clip-path="url(#card)"><rect width="{WIDTH}" height="{HEIGHT}" fill="{BACKGROUND}"/>{body}</g></svg>'
    )


def main():
    output = pathlib.Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    calendar = fetch_calendar(os.environ["GITHUB_LOGIN"], os.environ["GITHUB_TOKEN"])
    if calendar["totalContributions"] == 0:
        # A private profile can hide the numbers. Stopping here keeps the last good picture online.
        raise SystemExit("GitHub returned no contributions, so the picture was not updated.")
    (output / "commits.svg").write_text(draw(calendar, animated=True))
    (output / "commits-still.svg").write_text(draw(calendar, animated=False))
    print(f"Drew {calendar['totalContributions']} contributions")


if __name__ == "__main__":
    main()
