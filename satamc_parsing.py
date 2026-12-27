import datetime
import re
from collections.abc import Iterable
from typing import Optional

from satamc_cache import normalize_url
from satamc_models import MultiMarathonLog, RaceSection, Runner

SECTION_HEADING_PATTERN = re.compile(
    r"(?im)^(?:maraton|puolimaraton|ultra|lähtö|kisa|päivä|la|su|ti|ke|to|pe)\b.*?(?:\d+|aamu|ilta|1|2|3|4)?$"
)
FIRST_PLACE_PATTERN = re.compile(r"^\s*1[.)]\s+")
MARATHON_WORD_PATTERN = re.compile(r"\bmaraton\w*", re.IGNORECASE)
DATE_PATTERN = re.compile(
    r"(?<![0-9:.])(?P<day>0?[1-9]|[12][0-9]|3[01])\.(?P<month>0?[1-9]|1[0-2])\.(?P<year>\d{2,4})?(?![0-9:.])"
)
TIME_PATTERN = re.compile(r"\b\d{1,2}[.:]\d{2}[.:]\d{2}\b")
DATE_HEADING_PATTERN = re.compile(
    r"^(?:"
    r"(?P<day_a>0?[1-9]|[12][0-9]|3[01])\.(?P<month_a>0?[1-9]|1[0-2])\.(?P<year_a>\d{4})"
    r"|"
    r"(?:ma|ti|ke|to|pe|la|su|maanantai|tiistai|keskiviikko|torstai|perjantai|lauantai|sunnuntai)"
    r"\s+(?P<day_b>0?[1-9]|[12][0-9]|3[01])\.(?P<month_b>0?[1-9]|1[0-2])\.(?P<year_b>\d{4})?"
    r")(?:\b|\s|$)",
    re.IGNORECASE,
)
MULTI_PART_PATTERN = re.compile(
    r"\b(?:hepta|etappi|osakilpailu|päivä\s*\d+|lähtö\s*\d+|ilta|tupla)\b",
    re.IGNORECASE,
)
SERIES_ROW_PATTERN = re.compile(
    r"^(?:[MNmn]\d{2,3}|[MNmn]|yleinen|kunto|hölkkä|miehet|naiset)\b",
    re.IGNORECASE,
)
DATE_TIME_HEADING_PATTERN = re.compile(
    r"(?P<day>0?[1-9]|[12][0-9]|3[01])\.(?P<month>0?[1-9]|1[0-2])\.(?P<year>\d{4})"
    r"\s+klo\.?\s+(?P<hour>[0-9]|1[0-9]|2[0-3])(?:[:.]\d{2})?(?:[\s–—\-:|,.)]|$)",
    re.IGNORECASE,
)


def is_valid_date(day: int, month: int, year: Optional[int] = None) -> bool:
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return False
    if year is not None:
        try:
            datetime.date(int(year), int(month), int(day))
            return True
        except (ValueError, TypeError):
            return False
    if month == 2 and day > 29:
        return False
    return not (month in (4, 6, 9, 11) and day > 30)


def extract_article_text(soup) -> str:
    article = (
        soup.select_one("article .entry-content")
        or soup.select_one("article .post-content")
        or soup.select_one("article")
        or soup.body
    )
    if not article:
        return ""
    for tag in article.select(
        "nav, aside, footer, script, style, noscript, form,"
        " .sharedaddy, .jp-relatedposts, .comments-area,"
        " .cmplz-cookiebanner, .wpp-list"
    ):
        tag.decompose()
    return article.get_text("\n", strip=True)


def extract_title(soup, url: str) -> str:
    heading = soup.select_one("article h1") or soup.find("h1")
    if heading:
        return " ".join(heading.get_text(" ", strip=True).split())
    return url


def split_result_blocks(raw_text: str) -> list[RaceSection]:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return [RaceSection("koko sivu", "")]
    sections = []
    section_name = "osio 1"
    section_lines = []
    first_places = 0
    section_number = 1
    for line in lines:
        is_first_place = FIRST_PLACE_PATTERN.match(line) is not None
        is_heading = (
            len(line) <= 90
            and SECTION_HEADING_PATTERN.match(line) is not None
            and not SERIES_ROW_PATTERN.match(line)
            and not line.endswith(".")
        )
        if is_first_place and first_places >= 1 and len(section_lines) >= 5:
            sections.append(RaceSection(section_name, "\n".join(section_lines)))
            section_number += 1
            section_name = f"lähtö {section_number}"
            section_lines = []
            first_places = 0
        elif is_heading and len(section_lines) >= 15 and section_name != line:
            sections.append(RaceSection(section_name, "\n".join(section_lines)))
            section_number += 1
            section_name = line
            section_lines = []
            first_places = 0
        if is_first_place:
            first_places += 1
        section_lines.append(line)
    if section_lines:
        sections.append(RaceSection(section_name, "\n".join(section_lines)))
    return sections if len(sections) > 1 else [RaceSection("koko sivu", "\n".join(lines))]


def split_date_headed_sections(raw_text: str) -> list[RaceSection]:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return [RaceSection("koko sivu", "")]
    sections = []
    current_heading = None
    current_lines = []
    for line in lines:
        if TIME_PATTERN.search(line):
            current_lines.append(line)
            continue
        match = DATE_HEADING_PATTERN.match(line) if len(line) <= 100 else None
        if match:
            day = int(match.group("day_a") or match.group("day_b"))
            month = int(match.group("month_a") or match.group("month_b"))
            year_text = match.group("year_a") or match.group("year_b")
            year = int(year_text) if year_text else None
            if is_valid_date(day, month, year):
                if current_lines:
                    sections.append(
                        RaceSection(current_heading or "alku", "\n".join(current_lines))
                    )
                    current_lines = []
                current_heading = line
        current_lines.append(line)
    if current_lines:
        sections.append(RaceSection(current_heading or "koko sivu", "\n".join(current_lines)))
    return sections if len(sections) > 1 else [RaceSection("koko sivu", "\n".join(lines))]


def split_date_time_headed_sections(raw_text: str) -> list[RaceSection]:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    if not lines:
        return [RaceSection("koko sivu", "")]
    sections = []
    current_heading = None
    current_lines = []
    for line in lines:
        if TIME_PATTERN.search(line) and len(line) > 120:
            current_lines.append(line)
            continue
        match = DATE_TIME_HEADING_PATTERN.search(line) if len(line) <= 160 else None
        if match:
            day = int(match.group("day"))
            month = int(match.group("month"))
            year = int(match.group("year"))
            if is_valid_date(day, month, year):
                if current_lines:
                    sections.append(
                        RaceSection(current_heading or "alku", "\n".join(current_lines))
                    )
                    current_lines = []
                current_heading = line
        current_lines.append(line)
    if current_lines:
        sections.append(RaceSection(current_heading or "koko sivu", "\n".join(current_lines)))
    return sections if len(sections) > 1 else [RaceSection("koko sivu", "\n".join(lines))]


def select_sections(url: str, raw_text: str, exceptions):
    normalized_url = normalize_url(url)
    config = exceptions.get(normalized_url)
    mode = config.get("tila") if isinstance(config, dict) else None
    if mode == "pvm_klo":
        return split_date_time_headed_sections(raw_text), mode, True
    if mode == "paivamaaraotsikot":
        return split_date_headed_sections(raw_text), mode, True
    return split_result_blocks(raw_text), mode or "oletus", False


def _name_pattern(name):
    parts = name.lower().strip().split()
    pattern_parts = []
    for part in parts:
        if part.endswith("."):
            pattern_parts.append(re.escape(part[:-1]) + r"\.?")
        else:
            pattern_parts.append(re.escape(part) + r"\.?")
    return r"\s+".join(pattern_parts)


def name_is_in_text(text_lower: str, first_name: str, last_name: str) -> bool:
    first = _name_pattern(first_name)
    last = _name_pattern(last_name)
    optional_initial = r"(?:\s+[a-zåäö]\.?)?"
    patterns = [
        rf"(?<!\w)(?:{first}{optional_initial}\s+{last}|{last}{optional_initial}\s+{first})(?!\w)"
    ]
    first_parts = first_name.lower().strip().split()
    if len(first_parts) >= 2:
        primary_first = _name_pattern(first_parts[0])
        remaining_first = _name_pattern(" ".join(first_parts[1:]))
        patterns.append(rf"(?<!\w){last}\s+{remaining_first}\s+{primary_first}(?!\w)")
        patterns.append(rf"(?<!\w){primary_first}\s+{last}(?!\w)")
    return any(re.search(pattern, text_lower) is not None for pattern in patterns)


def matching_runner_names(text_lower: str, runners: Iterable[Runner]) -> list[str]:
    names = []
    seen = set()
    for runner in runners:
        name = f"{runner.first_name} {runner.last_name}"
        if name not in seen and name_is_in_text(
            text_lower, runner.first_name, runner.last_name
        ):
            seen.add(name)
            names.append(name)
    return names


def extract_valid_dates(text: str) -> set[str]:
    dates_by_line = []
    all_dates = set()
    for line in text.splitlines():
        if TIME_PATTERN.search(line):
            continue
        line_dates = set()
        for match in DATE_PATTERN.finditer(line):
            day = int(match.group("day"))
            month = int(match.group("month"))
            year_text = match.group("year")
            year = int(year_text) if year_text and len(year_text) == 4 else None
            if not is_valid_date(day, month, year):
                continue
            date_key = f"{day}.{month}.{year_text}" if year_text else f"{day}.{month}"
            line_dates.add(date_key)
            all_dates.add(date_key)
        if line_dates:
            dates_by_line.append(line_dates)
    distinct_across_lines = {
        date
        for index, dates in enumerate(dates_by_line)
        for date in dates
        if any(
            date not in other_dates
            for other_index, other_dates in enumerate(dates_by_line)
            if index != other_index
        )
    }
    if len(distinct_across_lines) >= 2:
        return distinct_across_lines
    if len(all_dates) <= 1:
        return all_dates
    return set()


def evaluate_multi_marathon_page(
    url: str, title: str, raw_text: str, sections: list[RaceSection]
) -> Optional[MultiMarathonLog]:
    section_count = len(sections)
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    first_places = sum(1 for line in lines if FIRST_PLACE_PATTERN.match(line))
    distinct_dates = extract_valid_dates(raw_text)
    multi_part_matches = sorted(
        {match.lower() for match in MULTI_PART_PATTERN.findall(raw_text)}
    )
    marathon_mentions = len(MARATHON_WORD_PATTERN.findall(raw_text))
    series_rows = sum(1 for line in lines if SERIES_ROW_PATTERN.match(line))
    score = 0
    reasons = []
    if len(distinct_dates) >= 2:
        score += 2
        reasons.append(f"{len(distinct_dates)} eri päivämäärää")
    if multi_part_matches:
        score += 2
        reasons.append("moniosa-avainsanat: " + ", ".join(multi_part_matches[:4]))
    if first_places >= 3 and first_places > series_rows:
        score += 1
        reasons.append(f"{first_places} kpl '1.'-listoja")
    if section_count >= 2 and score >= 1:
        reasons.append(f"jaettu {section_count} osioon")
    if marathon_mentions >= 8 and score >= 2:
        reasons.append(f"'maraton' {marathon_mentions}x")
    if score < 2:
        return None
    return MultiMarathonLog(
        title=title,
        url=url,
        section_count=section_count,
        marathon_mentions=marathon_mentions,
        reasons="; ".join(reasons),
    )


def print_exception_debug(
    url,
    title,
    mode,
    sections,
    target_first_name,
    target_last_name,
    runners: Optional[list[Runner]] = None,
    show_text=False,
):
    print(f"\n[DEBUG POIKKEUS] {title}")
    print(f"  URL: {url} | tila={mode} | osioita={len(sections)}")
    for index, (section_name, text) in enumerate(sections, start=1):
        text_lower = " ".join(text.lower().split())
        target_match = name_is_in_text(text_lower, target_first_name, target_last_name)
        target_name = f"{target_first_name} {target_last_name}"
        print(
            f"    {index}. {target_name}={str(target_match):<5} | "
            f"{len(text):6d} merkkiä | {section_name[:90]}"
        )
        if runners and target_match:
            matches = []
            for first_name, last_name in runners:
                if name_is_in_text(text_lower, first_name, last_name):
                    matches.append(f"{first_name} {last_name}")
            print(f"       Tunnistetut ({len(matches)}): {', '.join(matches)}")
        if show_text:
            print(f"       --- TEKSTI ALKAA (osio {index}) ---")
            print(text)
            print(f"       --- TEKSTI PÄÄTTYY (osio {index}) ---")
