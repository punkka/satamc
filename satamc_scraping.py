import re
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from satamc_cache import fetch_page, normalize_url

ARCHIVE_URL = "https://juoksija.fi/tulokset-kisat/page/{}/"
ARCHIVE_PAGE_PATTERN = re.compile(r"/tulokset-kisat/page/(\d+)/?")


def get_archive_page_count(cache, force_refresh=False, max_age_days=30):
    archive_url = ARCHIVE_URL.format(1)
    html = None
    fresh_front_page_fetched = False
    try:
        html, from_cache = fetch_page(
            archive_url,
            cache,
            force_refresh=force_refresh,
            delay=0.3,
            max_age_days=max_age_days,
        )
        if html and not from_cache:
            fresh_front_page_fetched = True
    except requests.RequestException:
        html = None

    if not html and not force_refresh:
        normalized_url = normalize_url(archive_url)
        for key in (archive_url, normalized_url):
            entry = cache.get(key)
            if isinstance(entry, dict) and "html" in entry:
                html = entry["html"]
                break

    if not html:
        return None, fresh_front_page_fetched

    soup = BeautifulSoup(html, "html.parser")
    pagination_areas = soup.select(
        "nav.navigation, nav.pagination, .nav-links, .pagination, .wp-pagenavi"
    )
    links = []
    for area in pagination_areas:
        links.extend(anchor.get("href", "") for anchor in area.find_all("a", href=True))
    if not links:
        links = [anchor.get("href", "") for anchor in soup.find_all("a", href=True)]

    page_numbers = []
    for href in links:
        if not isinstance(href, str):
            continue
        match = ARCHIVE_PAGE_PATTERN.search(href)
        if match:
            page_numbers.append(int(match.group(1)))
    return (max(page_numbers) if page_numbers else None), fresh_front_page_fetched


def is_individual_race_url(url):
    parsed_url = urlparse(url)
    if "juoksija.fi" not in parsed_url.netloc.lower():
        return False
    parts = parsed_url.path.strip("/").split("/")
    return len(parts) >= 2 and parts[0] == "tulokset-kisat" and parts[1] != "page"


def collect_race_links(max_pages, cache, force_refresh, max_age_days=30):
    links = set()
    for page_number in range(1, max_pages + 1):
        url = ARCHIVE_URL.format(page_number)
        print(f"Haetaan arkistosivua {page_number}/{max_pages}: {url}")
        try:
            html, _ = fetch_page(
                url,
                cache,
                force_refresh=force_refresh,
                delay=0.5,
                max_age_days=max_age_days,
            )
            if not html:
                print(f"  Sivun {page_number} haku pysähtyi tai epäonnistui.")
                break

            soup = BeautifulSoup(html, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = anchor.get("href")
                if not isinstance(href, str):
                    continue
                href = href.split("#")[0].split("?")[0]
                normalized_url = normalize_url(href)
                if is_individual_race_url(normalized_url):
                    links.add(normalized_url)
        except requests.RequestException as error:
            print(f"  Virhe sivulla {page_number}: {error}")
    return sorted(links)
