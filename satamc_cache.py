import datetime
import json
import re
import time
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import requests

DEFAULT_CACHE_DAYS = 30
HTTP_ATTEMPTS = 3
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MaratonTilastoSkripti/1.0)"
}


def normalize_url(url):
    if not url:
        return ""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = re.sub(r"/+", "/", parsed.path).rstrip("/") + "/"
    return urlunparse((scheme, netloc, path, "", "", ""))


def load_json_dict(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as source:
            data = json.load(source)
            if isinstance(data, dict):
                return data
            print(f"Varoitus: {path} ei sisällä JSON-objektia; käytetään tyhjää sanakirjaa.")
            return {}
    except json.JSONDecodeError as error:
        print(
            f"Varoitus: {path} ei ole kelvollista JSON-dataa "
            f"({error.msg}); käytetään tyhjää sanakirjaa."
        )
        return {}
    except OSError as error:
        print(f"Varoitus: {path} ei ole luettavissa: {error}; käytetään tyhjää sanakirjaa.")
        return {}


def load_exceptions(path):
    raw_exceptions = load_json_dict(path)
    exceptions = {}
    supported_modes = {"pvm_klo", "paivamaaraotsikot"}
    for url, config in raw_exceptions.items():
        normalized_url = normalize_url(url)
        if not normalized_url:
            continue
        if not isinstance(config, dict):
            print(
                f"Varoitus: poikkeuksen {normalized_url} asetuksen tulee olla "
                "JSON-objekti; ohitetaan."
            )
            continue
        mode = config.get("tila")
        if mode not in supported_modes:
            print(
                f"Varoitus: poikkeuksen {normalized_url} tila '{mode}' ei ole tuettu; "
                "käytetään oletusjäsennystä."
            )
            continue
        exceptions[normalized_url] = {"tila": mode}
    return exceptions


def save_cache(path, cache):
    path = Path(path)
    temporary_path = path.with_suffix(".tmp")
    try:
        with temporary_path.open("w", encoding="utf-8") as output:
            json.dump(cache, output, ensure_ascii=False)
        temporary_path.replace(path)
    except OSError as error:
        print(f"Virhe: välimuistin {path} tallennus epäonnistui: {error}")
        try:
            temporary_path.unlink(missing_ok=True)
        except OSError:
            pass


def cache_entry_is_fresh(entry, max_age_days):
    if max_age_days <= 0:
        return True
    if not isinstance(entry, dict):
        return False
    fetched = entry.get("haettu")
    if not fetched:
        return True
    try:
        fetched_at = datetime.datetime.fromisoformat(fetched)
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=datetime.timezone.utc)
        age = datetime.datetime.now(datetime.timezone.utc) - fetched_at
        return age <= datetime.timedelta(days=max_age_days)
    except (TypeError, ValueError):
        return True


def fetch_page(
    url,
    cache,
    force_refresh=False,
    delay=0.3,
    max_age_days=DEFAULT_CACHE_DAYS,
):
    normalized_url = normalize_url(url)
    if not force_refresh:
        for key in (url, normalized_url):
            entry = cache.get(key)
            if (
                isinstance(entry, dict)
                and "html" in entry
                and cache_entry_is_fresh(entry, max_age_days)
            ):
                return entry["html"], True

    last_error = None
    for attempt in range(1, HTTP_ATTEMPTS + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=20)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < HTTP_ATTEMPTS:
                retry_after = response.headers.get("Retry-After")
                try:
                    wait = (
                        float(retry_after)
                        if retry_after is not None
                        else 1.0 * (2 ** (attempt - 1))
                    )
                except (TypeError, ValueError):
                    wait = 1.0 * (2 ** (attempt - 1))
                time.sleep(min(max(wait, 0.0), 10.0))
                continue
            response.raise_for_status()
        except requests.RequestException as error:
            last_error = error
            failed_response = getattr(error, "response", None)
            status = getattr(failed_response, "status_code", None)
            if status is not None and status not in (429, 500, 502, 503, 504):
                break
            if status == 429 and failed_response is not None:
                retry_after = failed_response.headers.get("Retry-After")
                try:
                    wait = (
                        float(retry_after)
                        if retry_after is not None
                        else 1.0 * (2 ** (attempt - 1))
                    )
                except (TypeError, ValueError):
                    wait = 1.0 * (2 ** (attempt - 1))
            else:
                wait = 1.0 * (2 ** (attempt - 1))
            if attempt < HTTP_ATTEMPTS:
                time.sleep(min(max(wait, 0.0), 10.0))
            else:
                break
        else:
            html = response.text
            cache[normalized_url] = {
                "html": html,
                "haettu": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            if delay > 0:
                time.sleep(delay)
            return html, False

    if last_error:
        raise last_error
    return None, False
