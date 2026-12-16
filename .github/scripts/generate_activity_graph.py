
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from xml.sax.saxutils import escape


USERNAME = os.getenv("USERNAME", "joaoaldet")
TOKEN = os.getenv("GITHUB_TOKEN")

OUTPUT_DIR = "dist"
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "activity-graph.svg")

WIDTH = 900
HEIGHT = 300

COLORS = {
    "background": "#1a1b27",
    "text": "#c0caf5",
    "muted": "#565f89",
    "line": "#7aa2f7",
    "fill": "#7aa2f7",
    "grid": "#292e42",
}


def get_contributions():
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN não foi definido.")

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              firstDay
              contributionDays {
                contributionCount
              }
            }
          }
        }
      }
    }
    """

    payload = {
        "query": query,
        "variables": {"login": USERNAME},
    }

    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "activity-graph-generator",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Erro na API do GitHub ({error.code}): {details}"
        ) from error

    if "errors" in result:
        raise RuntimeError(
            "Erro GraphQL: " + json.dumps(result["errors"], ensure_ascii=False)
        )

    user = result.get("data", {}).get("user")
    if not user:
        raise RuntimeError(f"Usuário GitHub não encontrado: {USERNAME}")

    calendar = user["contributionsCollection"]["contributionCalendar"]

    return calendar


def generate_svg(calendar):
    weeks = calendar["weeks"]
    total = calendar["totalContributions"]

    values = [
        day["contributionCount"]
        for week in weeks
        for day in week["contributionDays"]
    ]

    if not values:
        raise RuntimeError("A API não retornou dias de contribuição.")

    max_value = max(values) or 1
    best_week = max(
        sum(day["contributionCount"] for day in week["contributionDays"])
        for week in weeks
    )

    left = 55
    right = 25
    top = 75
    bottom = 55

    chart_width = WIDTH - left - right
    chart_height = HEIGHT - top - bottom

    x_step = chart_width / max(len(values) - 1, 1)

    points = []

    for index, value in enumerate(values):
        x = left + index * x_step
        y = top + chart_height - (value / max_value) * chart_height
        points.append((x, y))

    line_path = "M " + " L ".join(
        f"{x:.2f},{y:.2f}" for x, y in points
    )

    area_path = (
        line_path
        + f" L {points[-1][0]:.2f},{top + chart_height}"
        + f" L {points[0][0]:.2f},{top + chart_height} Z"
    )

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}">',
        "<defs>",
        """
        <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#7aa2f7" stop-opacity="0.35"/>
            <stop offset="100%" stop-color="#7aa2f7" stop-opacity="0.01"/>
        </linearGradient>
        """,
        "</defs>",
        f'<rect width="{WIDTH}" height="{HEIGHT}" rx="12" fill="{COLORS["background"]}"/>',
        f'<text x="{left}" y="35" fill="{COLORS["text"]}" '
        'font-family="Segoe UI, Arial" font-size="17" font-weight="600">'
        "Contribution Activity</text>",
        f'<text x="{WIDTH - right}" y="35" text-anchor="end" '
        f'fill="{COLORS["muted"]}" font-family="Segoe UI, Arial" font-size="12">'
        f'{total:,} contributions in the last year</text>',
    ]

    # Linhas horizontais de referência
    for fraction in (0, 0.25, 0.5, 0.75, 1):
        y = top + chart_height * fraction

        svg.append(
            f'<line x1="{left}" y1="{y:.2f}" '
            f'x2="{WIDTH - right}" y2="{y:.2f}" '
            f'stroke="{COLORS["grid"]}" stroke-width="1"/>'
        )

    # Área e linha do gráfico
    svg.append(f'<path d="{area_path}" fill="url(#area)"/>')

    svg.append(
        f'<path d="{line_path}" fill="none" '
        f'stroke="{COLORS["line"]}" stroke-width="2.5" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )

    # Ponto final
    last_x, last_y = points[-1]
    svg.append(
        f'<circle cx="{last_x:.2f}" cy="{last_y:.2f}" r="4" '
        f'fill="{COLORS["line"]}"/>'
    )

    # Meses
    first_date = date.fromisoformat(weeks[0]["firstDay"])

    for index, week in enumerate(weeks):
        week_date = date.fromisoformat(week["firstDay"])

        if index == 0 or week_date.month != date.fromisoformat(
            weeks[index - 1]["firstDay"]
        ).month:
            x = left + index * 7 * x_step

            svg.append(
                f'<text x="{x:.2f}" y="{HEIGHT - 25}" '
                f'fill="{COLORS["muted"]}" '
                'font-family="Segoe UI, Arial" font-size="10">'
                f'{escape(week_date.strftime("%b"))}</text>'
            )

    # Estatísticas
    svg.append(
        f'<text x="{left}" y="{HEIGHT - 7}" '
        f'fill="{COLORS["text"]}" '
        'font-family="Segoe UI, Arial" font-size="11">'
        f'Best week: {best_week} contributions</text>'
    )

    svg.append("</svg>")

    return "\n".join(svg)


def main():
    print(f"Buscando contribuições de {USERNAME}...")

    calendar = get_contributions()
    svg = generate_svg(calendar)

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        file.write(svg)

    print(f"Gráfico gerado: {OUTPUT_FILE}")
    print(f"Total de contribuições: {calendar['totalContributions']}")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERRO: {error}", file=sys.stderr)
        sys.exit(1)
