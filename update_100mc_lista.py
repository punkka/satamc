import argparse
import csv
import io
import os
import sys
import tempfile
from pathlib import Path

import requests

SOURCE_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1L3LISeB2fXInz1GXIr_3oCtdJF-NeySo/export?format=csv"
)
CSV_PATH = Path(__file__).resolve().parent / "100mcLista.csv"
EXPECTED_HEADER = ("Sijoitus", "Naiset", "Etunimi", "Sukunimi")
REQUEST_TIMEOUT_SECONDS = 30


def parse_runner_list(csv_text: str) -> tuple[list[list[str]], int]:
    try:
        rows = list(csv.reader(io.StringIO(csv_text, newline="")))
    except csv.Error as error:
        raise ValueError(f"Ladattu tiedosto ei ole kelvollista CSV-dataa: {error}") from error

    if not rows or len(rows[0]) < len(EXPECTED_HEADER):
        raise ValueError("Ladatusta CSV-tiedostosta puuttuu odotettu otsikkorivi.")
    header = tuple(cell.strip() for cell in rows[0][: len(EXPECTED_HEADER)])
    if header != EXPECTED_HEADER:
        raise ValueError(
            "Ladatun CSV-tiedoston sarakkeet eivät vastaa 100mc-listaa "
            f"(löytyi: {', '.join(header)})."
        )

    runner_count = sum(
        1
        for row in rows[2:]
        if len(row) >= 4
        and row[2].strip()
        and row[3].strip()
        and row[2].strip().casefold() not in {"etunimi", "first name"}
    )
    if runner_count == 0:
        raise ValueError("Ladatusta CSV-tiedostosta ei löytynyt yhtään juoksijaa.")

    return rows, runner_count


def download_runner_list() -> tuple[list[list[str]], int]:
    response = requests.get(SOURCE_URL, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    try:
        csv_text = response.content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError("Ladattu CSV-tiedosto ei ole kelvollista UTF-8-dataa.") from error
    return parse_runner_list(csv_text)


def write_runner_list(rows: list[list[str]], path: Path = CSV_PATH) -> None:
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8-sig",
            newline="",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            csv.writer(output).writerows(rows)
            output.flush()
            os.fsync(output.fileno())
        temporary_path.replace(path)
    except OSError:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Päivittää 100mcLista.csv-tiedoston Satamc:n julkaisemasta listasta."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Lataa ja validoi listan mutta ei muuta 100mcLista.csv-tiedostoa.",
    )
    args = parser.parse_args(argv)

    try:
        rows, runner_count = download_runner_list()
        if args.dry_run:
            print(f"Lista on kelvollinen: {runner_count} juoksijaa. Tiedostoa ei muutettu.")
        else:
            write_runner_list(rows)
            print(f"Päivitettiin {CSV_PATH}: {runner_count} juoksijaa.")
    except (requests.RequestException, OSError, ValueError) as error:
        print(f"Virhe listan päivittämisessä: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
