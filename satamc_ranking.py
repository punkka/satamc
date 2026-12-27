from collections import Counter
from collections.abc import Iterable

from satamc_models import RaceMatch


def top_runners(counts: Counter[str], limit: int = 10) -> list[tuple[str, int]]:
    return sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0].casefold()),
    )[:limit]


def top_races(races: Iterable[RaceMatch], limit: int = 10) -> list[RaceMatch]:
    return sorted(
        races,
        key=lambda race: (
            -race.fellow_runner_count,
            race.title.casefold(),
            race.url,
        ),
    )[:limit]


def format_average(total_seconds: float, count: int) -> str:
    if count <= 0:
        return "ei näytteitä"
    return f"{total_seconds / count:.3f} s ({count} sivua)"
