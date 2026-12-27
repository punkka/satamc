from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from satamc_models import MultiMarathonLog, RaceMatch, RunnerRanking


def _safe_link(url: str) -> str:
    try:
        parsed_url = urlsplit(url)
        hostname = parsed_url.hostname
    except ValueError:
        return escape(url)
    if (
        parsed_url.scheme.lower() != "https"
        or hostname not in {"juoksija.fi", "www.juoksija.fi"}
    ):
        return escape(url)
    return (
        f'<a href="{escape(url, quote=True)}" rel="noopener noreferrer">'
        f"{escape(url)}</a>"
    )


def _render_section(
    title: str,
    headers: list[str],
    rows: list[list[str]],
    linked_column: int = -1,
    empty_message: str = "Ei tuloksia.",
) -> str:
    if not rows:
        return f"<section><h2>{escape(title)}</h2><p>{escape(empty_message)}</p></section>"

    table_headers = "".join(
        f"<th scope=\"col\">{escape(header)}</th>" for header in headers
    )
    table_rows = []
    for row in rows:
        cells = []
        for column, value in enumerate(row):
            content = _safe_link(value) if column == linked_column else escape(value)
            cells.append(f"<td>{content}</td>")
        table_rows.append(f"<tr>{''.join(cells)}</tr>")

    return (
        f"<section><h2>{escape(title)}</h2><div class=\"table-wrap\"><table>"
        f"<thead><tr>{table_headers}</tr></thead>"
        f"<tbody>{''.join(table_rows)}</tbody></table></div></section>"
    )


def _write_page(path: Path, title: str, sections: list[str]) -> None:
    document = f"""<!doctype html>
<html lang="fi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <style>
    :root {{ color-scheme: light; font-family: system-ui, sans-serif; }}
    body {{ margin: 0 auto; max-width: 1100px; padding: 1rem; color: #202b35; }}
    h1 {{ color: #174a70; }}
    section {{ margin: 2rem 0; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; }}
    th, td {{ padding: .65rem; border-bottom: 1px solid #d6dee5; text-align: left; }}
    th {{ background: #edf3f7; }}
    tbody tr:nth-child(even) {{ background: #f8fafb; }}
    a {{ color: #075a91; overflow-wrap: anywhere; }}
  </style>
</head>
<body>
  <h1>{escape(title)}</h1>
  {''.join(sections)}
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")


def write_html_reports(
    runner_rankings: list[RunnerRanking],
    race_rankings: list[RaceMatch],
    multi_marathon_log: list[MultiMarathonLog],
    csv_paths: tuple[Path, Path, Path],
    report_path: Path,
) -> list[Path]:
    runner_path, race_path, multi_marathon_path = (
        path.with_suffix(".html") for path in csv_paths
    )
    runner_rows = [
        [str(runner.rank), runner.name, str(runner.common_race_count)]
        for runner in runner_rankings
    ]
    race_rows = [
        [str(rank), race.title, str(race.fellow_runner_count), race.url]
        for rank, race in enumerate(race_rankings, start=1)
    ]
    multi_marathon_rows = [
        [
            entry.title,
            str(entry.section_count),
            str(entry.marathon_mentions),
            entry.reasons,
            entry.url,
        ]
        for entry in multi_marathon_log
    ]

    runner_section = _render_section(
        "TOP 10 kanssajuoksijat",
        ["Sija", "Nimi", "Yhteiset kisat"],
        runner_rows,
    )
    race_section = _render_section(
        "TOP 10 kisat",
        ["Sija", "Kisa", "Kanssajuoksijoita", "URL"],
        race_rows,
        linked_column=3,
    )
    multi_marathon_section = _render_section(
        "Mahdolliset monimaraton- tai moniosakisasivut",
        ["Kisa", "Lohkoja", "Maraton-mainintoja", "Syyt", "URL"],
        multi_marathon_rows,
        linked_column=4,
        empty_message="Mahdollisia monimaraton- tai moniosakisasivuja ei löytynyt.",
    )

    _write_page(runner_path, "TOP 10 kanssajuoksijat", [runner_section])
    _write_page(race_path, "TOP 10 kisat", [race_section])
    generated_paths = [report_path, runner_path, race_path]
    if multi_marathon_log:
        _write_page(
            multi_marathon_path,
            "Mahdolliset monimaraton- tai moniosakisasivut",
            [multi_marathon_section],
        )
        generated_paths.append(multi_marathon_path)

    _write_page(
        report_path,
        "Juoksija.fi kanssajuoksija-analyysi",
        [runner_section, race_section, multi_marathon_section],
    )
    return generated_paths
