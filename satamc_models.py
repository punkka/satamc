from collections import Counter
from typing import Any, NamedTuple


class Runner(NamedTuple):
    first_name: str
    last_name: str


class RunnerRanking(NamedTuple):
    rank: int
    name: str
    common_race_count: int


class RaceSection(NamedTuple):
    name: str
    text: str


class RaceMatch(NamedTuple):
    url: str
    title: str
    fellow_runner_count: int


class MultiMarathonLog(NamedTuple):
    title: str
    url: str
    section_count: int
    marathon_mentions: int
    reasons: str


class RacePageBatch(NamedTuple):
    cache: dict[str, Any]
    exceptions: dict[str, dict[str, str]]
    race_links: list[str]
    initial_cache_size: int
    fresh_front_page_fetched: bool


class AnalysisResult(NamedTuple):
    runner_counts: Counter[str]
    races: list[RaceMatch]
    multi_marathon_log: list[MultiMarathonLog]
    exception_sections: Counter[str]
    failed_pages: list[str]
    cached_page_count: int
    cached_seconds: float
    network_page_count: int
    network_seconds: float
