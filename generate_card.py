
import os
import math
import random
import base64
import requests

from datetime import date
from html import escape

# ==========================================
# CONFIGURATION
# ==========================================

USERNAME = "JOY4L10"
TOKEN = os.environ["GH_TOKEN"]
OUTPUT = "gitshooter.svg"

WIDTH = 840
HEIGHT = 230

BACKGROUND = "#0d1117"
BORDER = "#30363d"
TEXT = "#e6edf3"
MUTED = "#8b949e"
GREEN = "#39d353"

MOVE_SPEED = 45
FIRE_SPEED = 80

COLORS = [
    "#161b22",
    "#0e4429",
    "#006d32",
    "#26a641",
    "#39d353"
]

LEVELS = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4
}

# ==========================================
# GITHUB API
# ==========================================

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    avatarUrl(size: 80)

    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            weekday
            contributionCount
            contributionLevel
          }
        }
      }
    }

    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: [OWNER]
      privacy: PUBLIC
    ) {
      nodes {
        stargazerCount
      }
      pageInfo {
        hasNextPage
        endCursor
      }
    }
  }
}
"""


def fetch_data():
    cursor = None
    stars = 0
    user = None

    while True:

        response = requests.post(
            "https://api.github.com/graphql",
            headers={
                "Authorization": f"Bearer {TOKEN}"
            },
            json={
                "query": QUERY,
                "variables": {
                    "login": USERNAME,
                    "cursor": cursor
                }
            },
            timeout=30
        )

        response.raise_for_status()
        data = response.json()

        if "errors" in data:
            raise RuntimeError(data["errors"])

        page = data["data"]["user"]

        if page is None:
            raise RuntimeError("GitHub user not found")

        if user is None:
            user = page

        repositories = page["repositories"]

        stars += sum(
            repo["stargazerCount"]
            for repo in repositories["nodes"]
        )

        info = repositories["pageInfo"]

        if not info["hasNextPage"]:
            break

        cursor = info["endCursor"]

    return user, stars


# ==========================================
# STREAK CALCULATION
# ==========================================

def calculate_streaks(days):

    ordered = sorted(days, key=lambda d: d["date"])

    longest = 0
    streak = 0
    previous = None

    for day in ordered:

        current = date.fromisoformat(day["date"])

        if previous and (current - previous).days != 1:
            streak = 0

        if day["contributionCount"] > 0:
            streak += 1
            longest = max(longest, streak)
        else:
            streak = 0

        previous = current

    recent = ordered[:]

    if recent and recent[-1]["contributionCount"] == 0:
        recent.pop()

    current_streak = 0
    previous = None

    for day in reversed(recent):

        current = date.fromisoformat(day["date"])

        if previous and (previous - current).days != 1:
            break

        if day["contributionCount"] == 0:
            break

        current_streak += 1
        previous = current

    return longest, current_streak


# ==========================================
# CONTRIBUTION BASED ENEMY STRENGTH
# ==========================================

def enemy_health(count):

    if count >= 13:
        return 4

    if count >= 8:
        return 3

    if count >= 4:
        return 2

    if count >= 1:
        return 1

    return 0


# ==========================================
# PROFILE IMAGE
# ==========================================

def avatar_data(url):

    try:

        response = requests.get(url, timeout=20)
        response.raise_for_status()

        mime = response.headers.get(
            "Content-Type", "image/png"
        ).split(";")[0]

        if mime not in (
            "image/png",
            "image/jpeg",
            "image/webp",
            "image/gif"
        ):
            return ""

        encoded = base64.b64encode(
            response.content
        ).decode()

        return f"data:{mime};base64,{encoded}"

    except requests.RequestException:
        return ""


# ==========================================
# ANIMATION FUNCTION
# ==========================================

def animate(attribute, points, duration, discrete=False):

    times = ";".join(
        f"{t / duration:.9f}" for t, value in points
    )

    values = ";".join(
        str(value) for t, value in points
    )

    mode = "discrete" if discrete else "linear"

    return (
        f'<animate attributeName="{attribute}" '
        f'values="{values}" '
        f'keyTimes="{times}" '
        f'dur="{duration:.6f}s" '
        f'calcMode="{mode}" '
        f'repeatCount="indefinite"/>'
    )


# ==========================================
# GENERATE CARD
# ==========================================

def generate_card(user, stars):

    calendar = user[
        "contributionsCollection"
    ]["contributionCalendar"]

    weeks = calendar["weeks"]
    total = calendar["totalContributions"]

    name = escape(user["name"] or user["login"])
    login = escape(user["login"])
    avatar = avatar_data(user["avatarUrl"])

    cells = []
    all_days = []
    months = []

    step = 15
    cell_size = 11

    left = (WIDTH - len(weeks) * step) / 2 + 2
    top = 64

    previous_month = None

    for column, week in enumerate(weeks):

        for day in week["contributionDays"]:

            all_days.append(day)

            day_date = date.fromisoformat(day["date"])
            month = day_date.strftime("%b")

            if month != previous_month:

                months.append(
                    (left + column * step, month)
                )

                previous_month = month

            count = day["contributionCount"]

            cells.append({
                "x": left + column * step,
                "y": top + day["weekday"] * 13,
                "count": count,
                "level": LEVELS.get(
                    day["contributionLevel"], 0
                ),
                "health": enemy_health(count)
            })

    longest, current = calculate_streaks(all_days)

    # ======================================
    # RANDOM TARGETING
    # ======================================

    targets = [
        cell for cell in cells
        if cell["count"] > 0
    ]

    rng = random.Random(
        USERNAME + date.today().isoformat()
    )

    rng.shuffle(targets)

    movement = 30 + MOVE_SPEED * 2.5

    fire_interval = max(
        0.10, 0.50 - FIRE_SPEED * 0.0045
    )

    projectile_speed = 480

    ship_y = 171
    ship_x = WIDTH / 2

    time = 1.0

    ship_path = [
        (0, ship_x),
        (1, ship_x)
    ]

    pulses = []
    explosions = []

    for target in targets:

        tx = target["x"] + cell_size / 2
        ty = target["y"] + 5

        travel = abs(tx - ship_x) / movement

        if travel > 0:
            time += travel
            ship_path.append((time, tx))

        ship_x = tx

        flight = (
            ship_y - 12 - ty
        ) / projectile_speed

        for hit in range(target["health"]):

            start = time + hit * fire_interval
            end = start + flight

            pulses.append((tx, ty, start, end))

        destroyed = end
        regenerate = destroyed + 3

        target["destroyed"] = destroyed
        target["regenerate"] = regenerate

        explosions.append(
            (tx, ty, destroyed, target["level"])
        )

        time = destroyed + 0.12

        ship_path.append((time, ship_x))

    time += 3.5

    ship_path.append((time, ship_x))

    time += abs(WIDTH / 2 - ship_x) / movement + 0.1

    ship_path.append((time, WIDTH / 2))

    duration = time + 1

    ship_path.append((duration, WIDTH / 2))

    # ======================================
    # SVG CARD BACKGROUND
    # ======================================

    svg = [

        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}">',

        '<title>GitShooter Contribution Card</title>',

        f'<rect x="0.5" y="0.5" width="839" '
        f'height="229" rx="9" '
        f'fill="{BACKGROUND}" stroke="{BORDER}"/>',

        '<defs>'

        '<clipPath id="avatarClip">'
        '<circle cx="30" cy="25" r="16"/>'
        '</clipPath>'

        '<clipPath id="gameClip">'
        '<rect x="8" y="45" width="824" height="140"/>'
        '</clipPath>'

        '</defs>',

        '<g font-family="Arial, sans-serif">'
    ]

    # ======================================
    # PROFILE PICTURE
    # ======================================

    if avatar:

        svg.append(
            f'<image x="14" y="9" '
            f'width="32" height="32" '
            f'clip-path="url(#avatarClip)" '
            f'xlink:href="{avatar}"/>'
        )

    else:

        initial = escape(name[0].upper())

        svg.append(
            f'<circle cx="30" cy="25" r="16" '
            f'fill="#163222"/>'
            f'<text x="30" y="31" '
            f'text-anchor="middle" '
            f'font-size="17" fill="{GREEN}">'
            f'{initial}</text>'
        )

    # ======================================
    # PROFILE HEADER
    # ======================================

    svg.extend([

        f'<text x="54" y="22" font-size="17" '
        f'font-weight="600" fill="{TEXT}">'
        f'{name}</text>',

        f'<text x="54" y="37" font-size="11" '
        f'fill="{MUTED}">@{login}</text>',

        f'<text x="818" y="26" font-size="25" '
        f'font-weight="600" text-anchor="end" '
        f'fill="{GREEN}">{total:,}</text>',

        f'<text x="818" y="40" font-size="10" '
        f'text-anchor="end" fill="{MUTED}">'
        f'Contributions in the last year</text>'
    ])

    # ======================================
    # MONTH LABELS
    # ======================================

    last_label = -100

    for x, month in months:

        if x - last_label < 25 or x > 805:
            continue

        svg.append(
            f'<text x="{x}" y="57" '
            f'font-size="10" fill="{MUTED}">'
            f'{month}</text>'
        )

        last_label = x

    svg.append('<g clip-path="url(#gameClip)">')

    # ======================================
    # CONTRIBUTION BLOCKS
    # ======================================

    for cell in cells:

        x = cell["x"]
        y = cell["y"]

        color = COLORS[cell["level"]]

        svg.append(
            f'<rect x="{x}" y="{y}" '
            f'width="11" height="10" rx="2" '
            f'fill="{COLORS[0]}"/>'
        )

        if cell["level"] == 0:
            continue

        svg.append(
            f'<rect x="{x}" y="{y}" '
            f'width="11" height="10" rx="2" '
            f'fill="{color}">'
        )

        if "destroyed" in cell:

            destroyed = cell["destroyed"]
            regenerate = cell["regenerate"]

            svg.append(animate(
                "opacity",
                [
                    (0, 1),
                    (destroyed, 1),
                    (destroyed + 0.12, 0),
                    (regenerate, 0),
                    (regenerate + 0.3, 1),
                    (duration, 1)
                ],
                duration
            ))

        svg.append('</rect>')

    # ======================================
    # PULSE FIRING
    # ======================================

    for tx, ty, start, end in pulses:

        svg.append('<g opacity="0">')

        svg.append(animate(
            "opacity",
            [
                (0, 0),
                (start, 1),
                (end, 0),
                (duration, 0)
            ],
            duration,
            discrete=True
        ))

        for rx, ry, color, opacity in [

            (4, 8, GREEN, 0.20),
            (1.7, 5, "#bbf7d0", 1)

        ]:

            svg.append(
                f'<ellipse cx="{tx}" '
                f'cy="{ship_y - 12}" '
                f'rx="{rx}" ry="{ry}" '
                f'fill="{color}" opacity="{opacity}">'
            )

            svg.append(animate(
                "cy",
                [
                    (0, ship_y - 12),
                    (start, ship_y - 12),
                    (end, ty),
                    (duration, ty)
                ],
                duration
            ))

            svg.append('</ellipse>')

        svg.append('</g>')

    # ======================================
    # PIXEL DISINTEGRATION EFFECT
    # ======================================

    for tx, ty, hit, level in explosions:

        for _ in range(14):

            angle = rng.uniform(0, math.tau)
            distance = rng.uniform(8, 23)

            px = tx + math.cos(angle) * distance
            py = ty + math.sin(angle) * distance

            end = hit + 0.55

            svg.append(
                f'<rect x="{tx}" y="{ty}" '
                f'width="2" height="2" '
                f'fill="{COLORS[level]}" opacity="0">'
            )

            svg.append(animate(
                "opacity",
                [
                    (0, 0),
                    (hit - 0.001, 0),
                    (hit, 1),
                    (end, 0),
                    (duration, 0)
                ],
                duration
            ))

            svg.append(animate(
                "x",
                [
                    (0, tx),
                    (hit, tx),
                    (end, px),
                    (duration, px)
                ],
                duration
            ))

            svg.append(animate(
                "y",
                [
                    (0, ty),
                    (hit, ty),
                    (end, py),
                    (duration, py)
                ],
                duration
            ))

            svg.append('</rect>')

    # ======================================
    # ARROWHEAD SPACESHIP
    # ======================================

    times = ";".join(
        f"{t / duration:.9f}" for t, x in ship_path
    )

    positions = ";".join(
        f"{x:.3f} {ship_y}" for t, x in ship_path
    )

    svg.append(
        f'<g transform="translate(420 {ship_y})">'
    )

    svg.append(
        '<path d="M0 -12 L-8 7 L0 0 L8 7 Z" '
        'fill="#0d1117" stroke="#4ade80" '
        'stroke-width="1.5" stroke-linejoin="round"/>'
    )

    svg.append(
        '<animateTransform attributeName="transform" '
        'type="translate" '
        f'values="{positions}" '
        f'keyTimes="{times}" '
        f'dur="{duration:.6f}s" '
        'repeatCount="indefinite"/>'
    )

    svg.extend(['</g>', '</g>'])

    # ======================================
    # GITHUB STATISTICS
    # ======================================

    svg.append(
        '<path d="M15 188 H825" '
        'stroke="#26313b"/>'
    )

    stats = [

        (20, f"{longest} days", "Longest streak"),

        (230, f"{current} days", "Current streak"),

        (440, f"{stars:,}", "Stars earned")
    ]

    for x, value, label in stats:

        svg.extend([

            f'<text x="{x}" y="208" '
            f'font-size="16" font-weight="600" '
            f'fill="{TEXT}">{value}</text>',

            f'<text x="{x}" y="221" '
            f'font-size="10" fill="{MUTED}">'
            f'{label}</text>'
        ])

    # ======================================
    # CONTRIBUTION LEGEND
    # ======================================

    svg.append(
        f'<text x="697" y="211" font-size="10" '
        f'fill="{MUTED}">Less</text>'
    )

    for i, color in enumerate(COLORS):

        svg.append(
            f'<rect x="{725 + i * 13}" y="202" '
            f'width="10" height="10" rx="2" '
            f'fill="{color}"/>'
        )

    svg.append(
        f'<text x="793" y="211" font-size="10" '
        f'fill="{MUTED}">More</text>'
    )

    svg.extend(['</g>', '</svg>'])

    # ======================================
    # SAVE GENERATED SVG
    # ======================================

    with open(OUTPUT, "w", encoding="utf-8") as file:

        file.write("\n".join(svg))

    print(f"Generated {OUTPUT}")
    print(f"Total Contributions: {total}")
    print(f"Longest Streak: {longest}")
    print(f"Current Streak: {current}")
    print(f"Stars Earned: {stars}")
    print(f"Animation Duration: {duration:.1f}s")


# ==========================================
# MAIN PROGRAM
# ==========================================


# ==========================================
# GENERATE GITORBIT STREAK CARD
# ==========================================

def generate_orbit_card(user):

    calendar = user[
        "contributionsCollection"
    ]["contributionCalendar"]

    total = calendar["totalContributions"]

    days = [
        day
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    ]

    longest, current = calculate_streaks(days)

    svg = f"""
<svg xmlns="http://www.w3.org/2000/svg"
     width="840"
     height="185"
     viewBox="0 0 840 185">

    <title>GitOrbit Streak Stats</title>

    <defs>

        <filter id="glow">
            <feGaussianBlur stdDeviation="2.5"
                            result="blur"/>
            <feMerge>
                <feMergeNode in="blur"/>
                <feMergeNode in="SourceGraphic"/>
            </feMerge>
        </filter>

    </defs>

    <!-- Card background -->

    <rect x="1" y="1"
          width="838" height="183"
          rx="9"
          fill="#0d1117"
          stroke="#30363d"/>

    <!-- Section dividers -->

    <path d="M280 30V155 M560 30V155"
          stroke="#21262d"/>

    <g font-family="Arial, sans-serif"
       text-anchor="middle">

        <!-- TOTAL CONTRIBUTIONS -->

        <text x="140" y="81"
              fill="#e6edf3"
              font-size="35"
              font-weight="700">
            {total:,}
        </text>

        <text x="140" y="111"
              fill="#39d353"
              font-size="15">
            Total Contributions
        </text>

        <text x="140" y="133"
              fill="#8b949e"
              font-size="11">
            Last 12 months
        </text>

        <!-- ORBIT RINGS -->

        <circle cx="420" cy="72"
                r="43"
                stroke="#238636"
                stroke-width="1.5"
                fill="none"/>

        <circle cx="420" cy="72"
                r="52"
                stroke="#263b2d"
                stroke-dasharray="3 6"
                fill="none"/>

        <!-- OUTER ORBIT -->

        <g>

            <path d="M394 27 A52 52 0 0 1 420 20"
                  stroke="#39d353"
                  stroke-width="2"
                  stroke-linecap="round"
                  fill="none"/>

            <circle cx="420" cy="20"
                    r="3.5"
                    fill="#86efac"
                    filter="url(#glow)"/>

            <animateTransform
                attributeName="transform"
                type="rotate"
                from="0 420 72"
                to="360 420 72"
                dur="5s"
                repeatCount="indefinite"/>

        </g>

        <!-- INNER ORBIT -->

        <g>

            <circle cx="420" cy="115"
                    r="3"
                    fill="#39d353"
                    filter="url(#glow)"/>

            <animateTransform
                attributeName="transform"
                type="rotate"
                from="360 420 72"
                to="0 420 72"
                dur="8s"
                repeatCount="indefinite"/>

        </g>

        <!-- CURRENT STREAK -->

        <text x="420" y="85"
              fill="#39d353"
              font-size="36"
              font-weight="700">
            {current}
        </text>

        <text x="420" y="144"
              fill="#e6edf3"
              font-size="15"
              font-weight="600">
            Current Streak
        </text>

        <text x="420" y="164"
              fill="#8b949e"
              font-size="11">
            Consecutive days
        </text>

        <!-- LONGEST STREAK -->

        <text x="700" y="81"
              fill="#e6edf3"
              font-size="35"
              font-weight="700">
            {longest}
        </text>

        <text x="700" y="111"
              fill="#39d353"
              font-size="15">
            Longest Streak
        </text>

        <text x="700" y="133"
              fill="#8b949e"
              font-size="11">
            Last 12 months
        </text>

    </g>

</svg>
"""

    with open("gitorbit.svg", "w", encoding="utf-8") as file:
        file.write(svg.strip())

    print("GitOrbit card generated successfully!")
    print(f"Total Contributions: {total}")
    print(f"Current Streak: {current}")
    print(f"Longest Streak: {longest}")


# ==========================================
# MAIN PROGRAM
# ==========================================

if __name__ == "__main__":

    user, stars = fetch_data()

    generate_card(user, stars)

    generate_orbit_card(user)
