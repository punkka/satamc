import time
from collections import Counter
from pathlib import Path
import requests
from bs4 import BeautifulSoup
from satamc_parsing import (
    evaluate_multi_marathon_page as arvioi_monimaraton_sivu,
    extract_article_text as poimi_artikkelin_teksti,
    extract_title as poimi_otsikko,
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
from satamc_models import MultiMarathonLog, RaceMatch, Runner
from satamc_output import (
    filename_with_identifier,
    read_runners,
    write_multi_marathon_log,
    write_top_races,
    write_top_runners,
)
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
VALIMUISTI_TIEDOSTO = SKRIPTIKANSIO / "sivu_valimuisti.json"
POIKKEUKSET_TIEDOSTO = SKRIPTIKANSIO / "monimaraton_poikkeukset.json"
OMA_ETUNIMI = "Veikko"
OMA_SUKUNIMI = "Punkka"

OLETUS_MAX_ARKISTOSIVUT = 5
OLETUS_VALIMUISTIN_TAYTE = DEFAULT_CACHE_DAYS


def main():
    kokonais_alku = time.perf_counter()
    args = parse_arguments(
        OLETUS_MAX_ARKISTOSIVUT,
        OLETUS_VALIMUISTIN_TAYTE,
        OMA_ETUNIMI,
        OMA_SUKUNIMI,
    )
    kohde_etunimi = args.etunimi.strip()
    kohde_sukunimi = args.sukunimi.strip()

    if args.nimi_tunniste:
        tunniste = f"{kohde_etunimi}_{kohde_sukunimi}"
        tulos_csv = filename_with_identifier(TULOS_CSV, tunniste)
        kisat_csv = filename_with_identifier(KISAT_CSV, tunniste)
        monimaraton_csv = filename_with_identifier(MONIMARATON_LOKI_CSV, tunniste)
    else:
        tulos_csv = TULOS_CSV
        kisat_csv = KISAT_CSV
        monimaraton_csv = MONIMARATON_LOKI_CSV
        
    print(f"Luetaan nimet tiedostosta: {CSV_TIEDOSTO} (kohde: {kohde_etunimi} {kohde_sukunimi})")
    juoksijat: list[Runner] = read_runners(
        CSV_TIEDOSTO, kohde_etunimi, kohde_sukunimi
    )
    print(f"Ladattiin {len(juoksijat)} muuta 100+ juoksijaa.\n")

    if not juoksijat:
        print("Yhtään nimeä ei löytynyt! Tarkista tiedoston nimi sekä sarakkeet C ja D.")
        return

    valimuisti = lataa_json_sanakirja(VALIMUISTI_TIEDOSTO)
    nav_sivuja, tuore_etusivu_haettu = hae_arkistosivujen_maara(
        valimuisti,
        args.paivita_valimuisti,
        args.valimuistin_max_paivaa,
    )
    if nav_sivuja is not None:
        print(f"Navigaatiosta tunnistettu arkistosivuja: {nav_sivuja}")

    if args.kaikki_sivut:
        max_sivut = nav_sivuja if nav_sivuja is not None else max(1, args.max_sivut)
        if nav_sivuja is None:
            print("Varoitus: sivumäärää ei saatu navigaatiosta, käytetään --max-sivut-arvoa.")
    else:
        pyydetty = max(1, args.max_sivut)
        if nav_sivuja is not None and pyydetty > nav_sivuja:
            print(
                f"Pyydetty sivumäärä ({pyydetty}) rajattiin navigaation maksimiin ({nav_sivuja})."
            )
            max_sivut = nav_sivuja
        else:
            max_sivut = pyydetty
            
    poikkeukset = lataa_poikkeukset(POIKKEUKSET_TIEDOSTO)
    alkuperainen_koko = len(valimuisti)
    print(f"Välimuistissa {alkuperainen_koko} sivua ({VALIMUISTI_TIEDOSTO}).")
    if poikkeukset:
        print(f"Ladattiin {len(poikkeukset)} monimaraton-poikkeusta ({POIKKEUKSET_TIEDOSTO}).")

    kisalinkit = hae_tulossivujen_linkit(
        max_sivut,
        valimuisti,
        args.paivita_valimuisti,
        args.valimuistin_max_paivaa,
    )
    if args.debug_poikkeukset:
        for poikkeus_url in poikkeukset:
            if poikkeus_url not in kisalinkit:
                kisalinkit.append(poikkeus_url)
        kisalinkit = sorted(set(kisalinkit))

    print(f"\nLöydettiin {len(kisalinkit)} yksittäistä tulossivua.\n")

    juoksijalaskuri: Counter[str] = Counter()
    omat_kisat: list[RaceMatch] = []
    monimaraton_loki: list[MultiMarathonLog] = []
    nakyvat_monimaraton_urlit = set()
    poikkeus_osiot_yhteensa = Counter()

    cache_sivuja = 0
    cache_aika_s = 0.0
    verkko_sivuja = 0
    verkko_aika_s = 0.0
    epaonnistuneet_sivut = []

    for url in kisalinkit:
        norm_url = normalisoi_url(url)
        sivu_alku = time.perf_counter()
        try:
            html, tuli_valimuistista = fetch_page(
                norm_url,
                valimuisti,
                force_refresh=args.paivita_valimuisti,
                delay=0.3,
                max_age_days=args.valimuistin_max_paivaa,
            )
            if not html:
                epaonnistuneet_sivut.append(norm_url)
                continue

            soup = BeautifulSoup(html, "html.parser")
            otsikko = poimi_otsikko(soup, norm_url)
            raaka_teksti = poimi_artikkelin_teksti(soup)

            osiot, tila, kaytettiin_poikkeusta = valitse_osiot(
                norm_url, raaka_teksti, poikkeukset
            )

            if args.debug_poikkeukset and (kaytettiin_poikkeusta or norm_url in poikkeukset):
                tulosta_debug_poikkeukset(
                    norm_url,
                    otsikko,
                    tila,
                    osiot,
                    kohde_etunimi=kohde_etunimi,
                    kohde_sukunimi=kohde_sukunimi,
                    juoksijat=juoksijat,
                    nayta_tekstit=args.debug_tekstit,
                )
                
            if kaytettiin_poikkeusta:
                poikkeus_osiot_yhteensa[norm_url] = len(osiot)

            oma_osuma_sivulla = False

            for osio_nimi, osio_teksti in osiot:
                teksti_lower = " ".join(osio_teksti.lower().split())
                if nimi_loytyy_tekstista(teksti_lower, kohde_etunimi, kohde_sukunimi):
                    oma_osuma_sivulla = True
                    kisan_kanssajuoksijat = 0
                    loytyneet_osiossa = set()
                    for etu, suku in juoksijat:
                        if nimi_loytyy_tekstista(teksti_lower, etu, suku):
                            nimi_avain = f"{etu} {suku}"
                            if nimi_avain not in loytyneet_osiossa:
                                loytyneet_osiossa.add(nimi_avain)
                                juoksijalaskuri[nimi_avain] += 1
                                kisan_kanssajuoksijat += 1

                    kisan_nimi = (
                        otsikko if osio_nimi == "koko sivu" else f"{otsikko} — {osio_nimi}"
                    )
                    omat_kisat.append(
                        RaceMatch(norm_url, kisan_nimi, kisan_kanssajuoksijat)
                    )
                    lahde = "cache" if tuli_valimuistista else "verkko"
                    print(
                        f"[{len(omat_kisat)}] Osuma ({kisan_kanssajuoksijat} 100+ juoksijaa, {lahde}): {kisan_nimi}"
                    )

            if (
                oma_osuma_sivulla
                and not kaytettiin_poikkeusta
                and norm_url not in nakyvat_monimaraton_urlit
            ):
                merkinta = arvioi_monimaraton_sivu(norm_url, otsikko, raaka_teksti, osiot)
                if merkinta:
                    monimaraton_loki.append(merkinta)
                    nakyvat_monimaraton_urlit.add(norm_url)

            kesto = time.perf_counter() - sivu_alku
            if tuli_valimuistista:
                cache_sivuja += 1
                cache_aika_s += kesto
            else:
                verkko_sivuja += 1
                verkko_aika_s += kesto

        except requests.RequestException as e:
            print(f"Virhe sivulla {norm_url}: {e}")
            epaonnistuneet_sivut.append(norm_url)

    valimuisti_muuttui = (
        len(valimuisti) != alkuperainen_koko
        or verkko_sivuja > 0
        or tuore_etusivu_haettu
    )
    if valimuisti_muuttui:
        tallenna_valimuisti(VALIMUISTI_TIEDOSTO, valimuisti)
        print(
            f"\nVälimuisti päivitetty "
            f"({verkko_sivuja} uutta kisasivua, sivu 1 tuore={tuore_etusivu_haettu})."
        )
        
    if poikkeus_osiot_yhteensa:
        print("\nPoikkeuksilla jaetut sivut:")
        for u, maara in poikkeus_osiot_yhteensa.items():
            print(f"  - {maara} osiota | {u}")

    print("\n" + "=" * 60)
    print("HAKUTILANNE:")
    print("=" * 60)
    print(f"Onnistuneita yksittäisiä sivuja:     {len(kisalinkit) - len(set(epaonnistuneet_sivut))}")
    print(f"Epäonnistuneita yksittäisiä sivuja:  {len(set(epaonnistuneet_sivut))}")
    for epaonnistunut in sorted(set(epaonnistuneet_sivut)):
        print(f"  - {epaonnistunut}")

    top10_juoksijat = top_runners(juoksijalaskuri)
    top10_kisat = top_races(omat_kisat)

    print("\n" + "=" * 60)
    print(f"Läpikäytyjä omia kisaosioita: {len(omat_kisat)}")
    print("TOP 10 KANSSAJUOKSIJAT (kaikki matkat):")
    print("=" * 60)
    for sija, (nimi, maara) in enumerate(top10_juoksijat, start=1):
        print(f"{sija:2d}. {nimi:<28} {maara} yhteistä kisaa")

    print("\n" + "=" * 60)
    print("TOP 10 KISAT (eniten 100+ kanssajuoksijoita):")
    print("=" * 60)
    for sija, kisa in enumerate(top10_kisat, start=1):
        print(
            f"{sija:2d}. {kisa.fellow_runner_count:3d} juoksijaa | "
            f"{kisa.title}"
        )
        print(f"    {kisa.url}")

    write_top_runners(top10_juoksijat, tulos_csv)
    write_top_races(top10_kisat, kisat_csv)
    print(f"\nTulokset tallennettu: {tulos_csv} ja {kisat_csv}")

    if monimaraton_loki:
        write_multi_marathon_log(monimaraton_loki, monimaraton_csv)
        print("\n" + "=" * 60)
        print(f"MAHDOLLISET MONIMARATONSIVUT ({len(monimaraton_loki)} kpl):")
        print("=" * 60)
        for r in monimaraton_loki:
            print(f"- {r.title} [{r.reasons}]")
            print(f"  {r.url}")
        print(f"\nLoki tallennettu: {monimaraton_csv}")

    kokonaisaika_s = time.perf_counter() - kokonais_alku
    print("\n" + "=" * 60)
    print("AIKAMITTAUKSET:")
    print("=" * 60)
    print(f"Kokonaisaika:                          {kokonaisaika_s:.3f} s")
    print(f"Välimuistista / sivu (keskiarvo):      {format_average(cache_aika_s, cache_sivuja)}")
    print(f"Verkosta / sivu (keskiarvo):           {format_average(verkko_aika_s, verkko_sivuja)}")


if __name__ == "__main__":
    main()