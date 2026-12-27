import csv
import re
from pathlib import Path
from typing import Union

from satamc_models import MultiMarathonLog, RaceMatch, Runner, RunnerRanking

CSV_OUTPUT_ENCODING = "utf-8-sig"
CSV_DELIMITER = ";"
CSV_INPUT_ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def normalize_filename_part(text: str) -> str:
    transliteration = str.maketrans({"ä": "a", "ö": "o", "å": "a"})
    normalized = str(text).lower().translate(transliteration)
    return re.sub(r"[^a-z0-9]+", "_", normalized).strip("_")


def filename_with_identifier(path: Union[str, Path], identifier: str) -> str:
    path = Path(path)
    cleaned_identifier = normalize_filename_part(identifier)
    if not cleaned_identifier:
        return str(path)
    return str(
        path.with_name(
            f"{path.stem}_{cleaned_identifier}{path.suffix}"
        )
    )


def read_runners(
    path: Union[str, Path], target_first_name: str, target_last_name: str
) -> list[Runner]:
    runners = []

    for encoding in CSV_INPUT_ENCODINGS:
        try:
            with Path(path).open("r", encoding=encoding, newline="") as source:
                sample = source.read(2048)
                source.seek(0)
                delimiter = CSV_DELIMITER if sample.count(";") > sample.count(",") else ","
                reader = csv.reader(source, delimiter=delimiter)

                for row in reader:
                    if len(row) < 4:
                        continue
                    first_name = row[2].strip()
                    last_name = row[3].strip()
                    if not first_name or not last_name:
                        continue
                    if first_name.lower() in ("etunimi", "first name"):
                        continue
                    if (
                        first_name.lower() == target_first_name.lower()
                        and last_name.lower() == target_last_name.lower()
                    ):
                        continue
                    runners.append(Runner(first_name, last_name))
            break
        except UnicodeDecodeError:
            runners = []

    return list(dict.fromkeys(runners))


def write_top_runners(
    runners: list[RunnerRanking], path: Union[str, Path]
) -> None:
    with Path(path).open("w", encoding=CSV_OUTPUT_ENCODING, newline="") as output:
        writer = csv.writer(output, delimiter=CSV_DELIMITER)
        writer.writerow(["Sija", "Nimi", "Yhteiset kisat"])
        for runner in runners:
            writer.writerow(
                [runner.rank, runner.name, runner.common_race_count]
            )


def write_top_races(races: list[RaceMatch], path: Union[str, Path]) -> None:
    with Path(path).open("w", encoding=CSV_OUTPUT_ENCODING, newline="") as output:
        writer = csv.writer(output, delimiter=CSV_DELIMITER)
        writer.writerow(["Sija", "Kisa", "Kanssajuoksijoita", "URL"])
        for rank, race in enumerate(races, start=1):
            writer.writerow(
                [rank, race.title, race.fellow_runner_count, race.url]
            )


def write_multi_marathon_log(
    entries: list[MultiMarathonLog], path: Union[str, Path]
) -> None:
    with Path(path).open("w", encoding=CSV_OUTPUT_ENCODING, newline="") as output:
        writer = csv.writer(output, delimiter=CSV_DELIMITER)
        writer.writerow(["Kisa", "Lohkoja", "Maraton-mainintoja", "Syyt", "URL"])
        for entry in entries:
            writer.writerow(
                [
                    entry.title,
                    entry.section_count,
                    entry.marathon_mentions,
                    entry.reasons,
                    entry.url,
                ]
            )
