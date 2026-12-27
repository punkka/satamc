import time
from collections import Counter
from pathlib import Path
import requests
from bs4 import BeautifulSoup
from satamc_parsing import (
    evaluate_multi_marathon_page as arvioi_monimaraton_sivu,
    extract_article_text as poimi_artikkelin_teksti,
    extract_title as poimi_otsikko,
    matching_runner_names,
    name_is_in_text as nimi_loytyy_tekstista,
    print_exception_debug as tulosta_debug_poikkeukset,
    select_sections as valitse_osiot,
)
from satamc_cache import (
    DEFAULT_CACHE_DAYS,
    fetch_page,
    load_exceptions as lataa_poikkeukset,
    load_json_dict as lataa_json_sanakirja,
    normalize_url as normalisoi_url,
    save_cache as tallenna_valimuisti,
)
from satamc_cli import parse_arguments
from satamc_models import (
    AnalysisResult,
    MultiMarathonLog,
    RaceMatch,
    RacePageBatch,
    Runner,
    RunnerRanking,
)
from satamc_output import (
    filename_with_identifier,
    read_runners,
    write_multi_marathon_log,
    write_top_races,
    write_top_runners,
)
from satamc_html_output import write_html_reports
from satamc_ranking import format_average, top_races, top_runners
from satamc_scraping import (
    collect_race_links as hae_tulossivujen_linkit,
    get_archive_page_count as hae_arkistosivujen_maara,
)

# --- ASETUKSET ---
SKRIPTIKANSIO = Path(__file__).resolve().parent
CSV_TIEDOSTO = SKRIPTIKANSIO / "100mcLista.csv"
TULOS_CSV = SKRIPTIKANSIO / "top10_kanssajuoksijat.csv"
KISAT_CSV = SKRIPTIKANSIO / "top10_kisat.csv"
MONIMARATON_LOKI_CSV = SKRIPTIKANSIO / "monimaraton_sivut.csv"
RAPORTTI_HTML = SKRIPTIKANSIO / "raportti.html"
VALIMUISTI_TIEDOSTO = SKRIPTIKANSIO / "sivu_valimuisti.json"
POIKKEUKSET_TIEDOSTO = SKRIPTIKANSIO / "monimaraton_poikkeukset.json"
OMA_ETUNIMI = "Veikko"
OMA_SUKUNIMI = "Punkka"

OLETUS_MAX_ARKISTOSIVUT = 5
OLETUS_VALIMUISTIN_TAYTE = DEFAULT_CACHE_DAYS


def get_output_paths(args) -> tuple[Path, Path, Path, Path]:
    if args.nimi_tunniste:
        identifier = f"{args.etunimi}_{args.sukunimi}"
        return (
            Path(filename_with_identifier(TULOS_CSV, identifier)),
            Path(filename_with_identifier(KISAT_CSV, identifier)),
            Path(filename_with_identifier(MONIMARATON_LOKI_CSV, identifier)),
            Path(filename_with_identifier(RAPORTTI_HTML, identifier)),
        )
    return TULOS_CSV, KISAT_CSV, MONIMARATON_LOKI_CSV, RAPORTTI_HTML


def load_target_runners(first_name: str, last_name: str) -> list[Runner]:
    print(f"Luetaan nimet tiedostosta: {CSV_TIEDOSTO} (kohde: {first_name} {last_name})")
    runners = read_runners(CSV_TIEDOSTO, first_name, last_name)
    print(f"Ladattiin {len(runners)} muuta 100+ juoksijaa.\n")
    return runners


def resolve_archive_page_count(args, archive_page_count):
    if args.kaikki_sivut:
        if archive_page_count is None:
            print("Varoitus: sivumäärää ei saatu navigaatiosta, käytetään --max-sivut-arvoa.")
            return max(1, args.max_sivut)
        return archive_page_count

    requested = max(1, args.max_sivut)
    if archive_page_count is not None and requested > archive_page_count:
        print(
            f"Pyydetty sivumäärä ({requested}) rajattiin navigaation maksimiin "
            f"({archive_page_count})."
        )
        return archive_page_count
    return requested


def collect_race_pages(args) -> RacePageBatch:
    cache = lataa_json_sanakirja(VALIMUISTI_TIEDOSTO)
    archive_page_count, front_page_fetched = hae_arkistosivujen_maara(
        cache,
        args.paivita_valimuisti,
        args.valimuistin_max_paivaa,
    )
    if archive_page_count is not None:
        print(f"Navigaatiosta tunnistettu arkistosivuja: {archive_page_count}")

    max_pages = resolve_archive_page_count(args, archive_page_count)
    exceptions = lataa_poikkeukset(POIKKEUKSET_TIEDOSTO)
    initial_cache_size = len(cache)
    print(f"Välimuistissa {initial_cache_size} sivua ({VALIMUISTI_TIEDOSTO}).")
    if exceptions:
        print(
            f"Ladattiin {len(exceptions)} monimaraton-poikkeusta "
            f"({POIKKEUKSET_TIEDOSTO})."
        )

    race_links = hae_tulossivujen_linkit(
        max_pages,
        cache,
        args.paivita_valimuisti,
        args.valimuistin_max_paivaa,
    )
    if args.debug_poikkeukset:
        race_links = sorted(set(race_links).union(exceptions))

    print(f"\nLöydettiin {len(race_links)} yksittäistä tulossivua.\n")
    return RacePageBatch(
        cache,
        exceptions,
        race_links,
        initial_cache_size,
        front_page_fetched,
    )


def analyze_race_pages(
    batch: RacePageBatch,
    args,
    runners: list[Runner],
    target_first_name: str,
    target_last_name: str,
) -> AnalysisResult:
    runner_counts: Counter[str] = Counter()
    races: list[RaceMatch] = []
    multi_marathon_log: list[MultiMarathonLog] = []
    exception_sections: Counter[str] = Counter()
    seen_multi_marathon_urls: set[str] = set()
    failed_pages: list[str] = []
    cached_page_count = 0
    cached_seconds = 0.0
    network_page_count = 0
    network_seconds = 0.0

    for url in batch.race_links:
        normalized_url = normalisoi_url(url)
        page_start = time.perf_counter()
        try:
            html, from_cache = fetch_page(
                normalized_url,
                batch.cache,
                force_refresh=args.paivita_valimuisti,
                delay=0.3,
                max_age_days=args.valimuistin_max_paivaa,
            )
            if not html:
                failed_pages.append(normalized_url)
                continue

            soup = BeautifulSoup(html, "html.parser")
            title = poimi_otsikko(soup, normalized_url)
            raw_text = poimi_artikkelin_teksti(soup)
            sections, mode, used_exception = valitse_osiot(
                normalized_url, raw_text, batch.exceptions
            )

            if args.debug_poikkeukset and (
                used_exception or normalized_url in batch.exceptions
            ):
                tulosta_debug_poikkeukset(
                    normalized_url,
                    title,
                    mode,
                    sections,
                    target_first_name=target_first_name,
                    target_last_name=target_last_name,
                    runners=runners,
                    show_text=args.debug_tekstit,
                )

            if used_exception:
                exception_sections[normalized_url] = len(sections)

            target_found = False
            for section_name, section_text in sections:
                normalized_text = " ".join(section_text.lower().split())
                if not nimi_loytyy_tekstista(
                    normalized_text, target_first_name, target_last_name
                ):
                    continue

                target_found = True
                co_runners = matching_runner_names(normalized_text, runners)
                for name in co_runners:
                    runner_counts[name] += 1
                fellow_runner_count = len(co_runners)
                race_title = (
                    title if section_name == "koko sivu"
                    else f"{title} — {section_name}"
                )
                races.append(
                    RaceMatch(normalized_url, race_title, fellow_runner_count)
                )
                source = "cache" if from_cache else "verkko"
                print(
                    f"[{len(races)}] Osuma ({fellow_runner_count} 100+ juoksijaa, "
                    f"{source}): {race_title}"
                )

            if (
                target_found
                and not used_exception
                and normalized_url not in seen_multi_marathon_urls
            ):
                log_entry = arvioi_monimaraton_sivu(
                    normalized_url, title, raw_text, sections
                )
                if log_entry:
                    multi_marathon_log.append(log_entry)
                    seen_multi_marathon_urls.add(normalized_url)

            elapsed = time.perf_counter() - page_start
            if from_cache:
                cached_page_count += 1
                cached_seconds += elapsed
            else:
                network_page_count += 1
                network_seconds += elapsed

        except requests.RequestException as error:
            print(f"Virhe sivulla {normalized_url}: {error}")
            failed_pages.append(normalized_url)

    return AnalysisResult(
        runner_counts,
        races,
        multi_marathon_log,
        exception_sections,
        failed_pages,
        cached_page_count,
        cached_seconds,
        network_page_count,
        network_seconds,
    )


def save_cache_if_changed(batch: RacePageBatch, result: AnalysisResult) -> None:
    cache_changed = (
        len(batch.cache) != batch.initial_cache_size
        or result.network_page_count > 0
        or batch.fresh_front_page_fetched
    )
    if cache_changed:
        tallenna_valimuisti(VALIMUISTI_TIEDOSTO, batch.cache)
        print(
            f"\nVälimuisti päivitetty "
            f"({result.network_page_count} uutta kisasivua, "
            f"sivu 1 tuore={batch.fresh_front_page_fetched})."
        )


def print_exception_sections(exception_sections: Counter[str]) -> None:
    if not exception_sections:
        return
    print("\nPoikkeuksilla jaetut sivut:")
    for url, section_count in exception_sections.items():
        print(f"  - {section_count} osiota | {url}")


def print_search_status(batch: RacePageBatch, result: AnalysisResult) -> None:
    failed_pages = set(result.failed_pages)
    print("\n" + "=" * 60)
    print("HAKUTILANNE:")
    print("=" * 60)
    print(f"Onnistuneita yksittäisiä sivuja:     {len(batch.race_links) - len(failed_pages)}")
    print(f"Epäonnistuneita yksittäisiä sivuja:  {len(failed_pages)}")
    for url in sorted(failed_pages):
        print(f"  - {url}")


def print_rankings(
    runner_rankings: list[RunnerRanking],
    race_rankings: list[RaceMatch],
    total_race_count: int,
) -> None:
    print("\n" + "=" * 60)
    print(f"Läpikäytyjä omia kisaosioita: {total_race_count}")
    print("TOP 10 KANSSAJUOKSIJAT (kaikki matkat):")
    print("=" * 60)
    for runner in runner_rankings:
        print(
            f"{runner.rank:2d}. {runner.name:<28} "
            f"{runner.common_race_count} yhteistä kisaa"
        )

    print("\n" + "=" * 60)
    print("TOP 10 KISAT (eniten 100+ kanssajuoksijoita):")
    print("=" * 60)
    for rank, race in enumerate(race_rankings, start=1):
        print(f"{rank:2d}. {race.fellow_runner_count:3d} juoksijaa | {race.title}")
        print(f"    {race.url}")


def write_analysis_outputs(
    runner_rankings: list[RunnerRanking],
    race_rankings: list[RaceMatch],
    multi_marathon_log: list[MultiMarathonLog],
    output_paths: tuple[Path, Path, Path, Path],
) -> None:
    runner_path, race_path, multi_marathon_path, report_path = output_paths
    write_top_runners(runner_rankings, runner_path)
    write_top_races(race_rankings, race_path)
    print(f"\nTulokset tallennettu: {runner_path} ja {race_path}")

    if multi_marathon_log:
        write_multi_marathon_log(multi_marathon_log, multi_marathon_path)
        print("\n" + "=" * 60)
        print(f"MAHDOLLISET MONIMARATONSIVUT ({len(multi_marathon_log)} kpl):")
        print("=" * 60)
        for entry in multi_marathon_log:
            print(f"- {entry.title} [{entry.reasons}]")
            print(f"  {entry.url}")
        print(f"\nLoki tallennettu: {multi_marathon_path}")

    html_paths = write_html_reports(
        runner_rankings,
        race_rankings,
        multi_marathon_log,
        (runner_path, race_path, multi_marathon_path),
        report_path,
    )
    print("HTML-sivut tallennettu: " + ", ".join(str(path) for path in html_paths))


def print_timing(start_time: float, result: AnalysisResult) -> None:
    total_seconds = time.perf_counter() - start_time
    print("\n" + "=" * 60)
    print("AIKAMITTAUKSET:")
    print("=" * 60)
    print(f"Kokonaisaika:                          {total_seconds:.3f} s")
    print(
        f"Välimuistista / sivu (keskiarvo):      "
        f"{format_average(result.cached_seconds, result.cached_page_count)}"
    )
    print(
        f"Verkosta / sivu (keskiarvo):           "
        f"{format_average(result.network_seconds, result.network_page_count)}"
    )


def main():
    start_time = time.perf_counter()
    args = parse_arguments(
        OLETUS_MAX_ARKISTOSIVUT,
        OLETUS_VALIMUISTIN_TAYTE,
        OMA_ETUNIMI,
        OMA_SUKUNIMI,
    )
    target_first_name = args.etunimi.strip()
    target_last_name = args.sukunimi.strip()
    output_paths = get_output_paths(args)
    runners = load_target_runners(target_first_name, target_last_name)

    if not runners:
        print("Yhtään nimeä ei löytynyt! Tarkista tiedoston nimi sekä sarakkeet C ja D.")
        return

    batch = collect_race_pages(args)
    result = analyze_race_pages(
        batch, args, runners, target_first_name, target_last_name
    )
    save_cache_if_changed(batch, result)
    print_exception_sections(result.exception_sections)
    print_search_status(batch, result)

    runner_rankings = top_runners(result.runner_counts)
    race_rankings = top_races(result.races)
    print_rankings(runner_rankings, race_rankings, len(result.races))
    write_analysis_outputs(
        runner_rankings, race_rankings, result.multi_marathon_log, output_paths
    )
    print_timing(start_time, result)


if __name__ == "__main__":
    main()