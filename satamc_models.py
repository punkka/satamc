from typing import NamedTuple


class Runner(NamedTuple):
    first_name: str
    last_name: str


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
