from collections import Counter
from collections.abc import Iterable

from satamc_models import RaceMatch, RunnerRanking


def top_runners(counts: Counter[str], limit: int = 10) -> list[RunnerRanking]:
    ordered_runners = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0].casefold()),
    )[:limit]
    rankings = []
    current_rank = 0
    previous_count = None
    for position, (name, count) in enumerate(ordered_runners, start=1):
        if count != previous_count:
            current_rank = position
            previous_count = count
        rankings.append(RunnerRanking(current_rank, name, count))
    return rankings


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
