
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import date, timedelta
from xml.sax.saxutils import escape

USERNAME = os.getenv("USERNAME", "joaoaldet")
TOKEN = os.getenv("GITHUB_TOKEN")

OUTPUT = "dist/activity-graph.svg"

# Dimensões e tema Tokyo Night
WIDTH = 900
HEIGHT = 300

BG = "#1a1b27"
TEXT = "#a9b1d6"
TITLE = "#c0caf5"
GRID = "#292e42"
LINE = "#70a5fd"
POINT = "#bf91f3"
BORDER = "#292e42"


def fetch_contributions():
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN não foi definido.")

    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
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

    payload = {
        "query": query,
        "variables": {"login": USERNAME}
    }

    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "activity-graph-generator"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"GitHub API retornou HTTP {error.code}: {details}"
        ) from error

    if result.get("errors"):
        raise RuntimeError(
            "Erro GraphQL: " +
            json.dumps(result["errors"], ensure_ascii=False)
        )

    user = result.get("data", {}).get("user")

    if not user:
        raise RuntimeError(f"Usuário não encontrado: {USERNAME}")

    calendar = user["contributionsCollection"]["contributionCalendar"]

    daily_data = {}

    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            daily_data[date.fromisoformat(day["date"])] = (
                day["contributionCount"]
            )

    return daily_data


def smooth_path(points):
    """Cria uma curva suave entre os pontos diários."""
    if len(points) < 2:
        return ""

    path = f"M {points[0][0]:.2f},{points[0][1]:.2f}"

    for index in range(len(points) - 1):
        x1, y1 = points[index]
        x2, y2 = points[index + 1]

        middle_x = (x1 + x2) / 2

        path += (
            f" C {middle_x:.2f},{y1:.2f}"
            f" {middle_x:.2f},{y2:.2f}"
            f" {x2:.2f},{y2:.2f}"
        )

    return path


def generate_svg(daily_data):
    today = date.today()

    # Últimos 31 dias, incluindo hoje
    dates = [
        today - timedelta(days=30 - index)
        for index in range(31)
    ]

    values = [
        daily_data.get(day, 0)
        for day in dates
    ]

    total = sum(values)
    maximum = max(values) if values else 0

    # Área reservada para os eixos e o gráfico
    left = 65
    right = 25
    top = 65
    bottom = 55

    chart_width = WIDTH - left - right
    chart_height = HEIGHT - top - bottom

    # Escala vertical
    y_max = max(4, ((maximum + 3) // 4) * 4)

    def x_position(index):
        return left + (index / 30) * chart_width

    def y_position(value):
        return top + chart_height - (
            value / y_max
        ) * chart_height

    points = [
        (x_position(i), y_position(value))
        for i, value in enumerate(values)
    ]

    line_path = smooth_path(points)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}">',

        """
        <defs>
          <clipPath id="chartClip">
            <rect x="65" y="65" width="810" height="180"/>
          </clipPath>
        </defs>
        """,

        f'<rect width="{WIDTH}" height="{HEIGHT}" '
        f'rx="6" fill="{BG}"/>',

        # Título
        f'<text x="{WIDTH / 2}" y="31" '
        f'text-anchor="middle" '
        f'font-family="Arial, sans-serif" '
        f'font-size="18" font-weight="600" '
        f'fill="{TITLE}">'
        f"{escape(USERNAME)}'s Activity Graph</text>",

        # Total de contribuições
        f'<text x="{WIDTH / 2}" y="49" '
        f'text-anchor="middle" '
        f'font-family="Arial, sans-serif" '
        f'font-size="10" fill="{TEXT}">'
        f'{total} contributions in the last 31 days</text>',
    ]

    # Linhas horizontais e valores do eixo Y
    for tick in range(5):
        value = y_max * tick / 4
        y = y_position(value)

        svg.append(
            f'<line x1="{left}" y1="{y:.2f}" '
            f'x2="{WIDTH - right}" y2="{y:.2f}" '
            f'stroke="{GRID}" stroke-width="1"/>'
        )

        svg.append(
            f'<text x="{left - 12}" y="{y + 4:.2f}" '
            f'text-anchor="end" '
            f'font-family="Arial, sans-serif" '
            f'font-size="10" fill="{TEXT}">'
            f'{int(value)}</text>'
        )

    # Linha vertical de referência no início
    svg.append(
        f'<line x1="{left}" y1="{top}" '
        f'x2="{left}" y2="{top + chart_height}" '
        f'stroke="{GRID}" stroke-width="1"/>'
    )

    # Linha diária
    svg.append('<g clip-path="url(#chartClip)">')

    svg.append(
        f'<path d="{line_path}" fill="none" '
        f'stroke="{LINE}" stroke-width="2.5" '
        f'stroke-linecap="round" '
        f'stroke-linejoin="round"/>'
    )

    # Pontos de cada dia
    for index, (x, y) in enumerate(points):
        value = values[index]

        svg.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3" '
            f'fill="{POINT}" stroke="{BG}" stroke-width="1"/>'
        )

    svg.append("</g>")

    # Datas no eixo X: marcações espaçadas ao longo dos 31 dias
    label_indexes = [0, 5, 10, 15, 20, 25, 30]

    for index in label_indexes:
        x = x_position(index)
        label = dates[index].strftime("%b %d")

        svg.append(
            f'<text x="{x:.2f}" y="{HEIGHT - 25}" '
            f'text-anchor="middle" '
            f'font-family="Arial, sans-serif" '
            f'font-size="10" fill="{TEXT}">'
            f'{label}</text>'
        )

    # Borda discreta
    svg.append(
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" '
        f'height="{HEIGHT - 1}" rx="6" '
        f'fill="none" stroke="{BORDER}" stroke-width="1"/>'
    )

    svg.append("</svg>")

    return "\n".join(svg)


def main():
    print(f"Buscando atividade diária de {USERNAME}...")

    daily_data = fetch_contributions()
    svg = generate_svg(daily_data)

    os.makedirs("dist", exist_ok=True)

    with open(OUTPUT, "w", encoding="utf-8") as file:
        file.write(svg)

    print(f"Gráfico gerado: {OUTPUT}")
    print("Período: últimos 31 dias.")
    print("Dados organizados por dia.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERRO: {error}", file=sys.stderr)
        sys.exit(1)
