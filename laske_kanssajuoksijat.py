import argparse
import csv
import datetime
import json
import re
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse, urlunparse
import requests
from bs4 import BeautifulSoup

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
OLETUS_VALIMUISTIN_TAYTE = 30
OLETUS_HTTP_YRITYKSET = 3
TULOSARKISTO_URL = "https://juoksija.fi/tulokset-kisat/page/{}/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; MaratonTilastoSkripti/1.0)"
}

OSIO_OTSIKKO_KAAVA = re.compile(
    r"(?im)^(?:maraton|puolimaraton|ultra|lähtö|kisa|päivä|la|su|ti|ke|to|pe)\b.*?(?:\d+|aamu|ilta|1|2|3|4)?$"
)
SIJOITUS_YKKONEN_KAAVA = re.compile(r"^\s*1[.)]\s+")
MARATON_SANA_KAAVA = re.compile(r"\bmaraton\w*", re.IGNORECASE)

PVM_KAAVA = re.compile(
    r"(?<![0-9:.])(?P<pv>0?[1-9]|[12][0-9]|3[01])\.(?P<kk>0?[1-9]|1[0-2])\.(?P<vv>\d{2,4})?(?![0-9:.])"
)
AIKA_KAAVA = re.compile(r"\b\d{1,2}[.:]\d{2}[.:]\d{2}\b")

OTSIKKO_PVM_KAAVA = re.compile(
    r"^(?:"
    r"(?P<pv_a>0?[1-9]|[12][0-9]|3[01])\.(?P<kk_a>0?[1-9]|1[0-2])\.(?P<vv_a>\d{4})"
    r"|"
    r"(?:ma|ti|ke|to|pe|la|su|maanantai|tiistai|keskiviikko|torstai|perjantai|lauantai|sunnuntai)"
    r"\s+(?P<pv_b>0?[1-9]|[12][0-9]|3[01])\.(?P<kk_b>0?[1-9]|1[0-2])\.(?P<vv_b>\d{4})?"
    r")(?:\b|\s|$)",
    re.IGNORECASE,
)

MONIOSA_KAAVA = re.compile(
    r"\b(?:hepta|etappi|osakilpailu|päivä\s*\d+|lähtö\s*\d+|ilta|tupla)\b",
    re.IGNORECASE,
)
SARJA_RIVI_KAAVA = re.compile(
    r"^(?:[MNmn]\d{2,3}|[MNmn]|yleinen|kunto|hölkkä|miehet|naiset)\b",
    re.IGNORECASE,
)

SIVU_NUMERO_KAAVA = re.compile(r"/tulokset-kisat/page/(\d+)/?")


def hae_arkistosivujen_maara(
    valimuisti,
    paivita_valimuisti=False,
    valimuistin_max_paivaa=OLETUS_VALIMUISTIN_TAYTE,
):
    """
    Hakee arkistosivujen kokonaismäärän navigaatiosta aina tuoreelta sivulta 1.
    Palauttaa (maara_tai_none, tuore_etusivu_haettu).
    """
    aloitus_url = TULOSARKISTO_URL.format(1)
    html = None
    tuore_etusivu_haettu = False

    try:
        html, tuli_valimuistista = hae_sivu_html(
            aloitus_url,
            valimuisti,
            paivita=True,
            viive=0.3,
            valimuistin_max_paivaa=valimuistin_max_paivaa,
        )
        if html and not tuli_valimuistista:
            tuore_etusivu_haettu = True
    except requests.RequestException:
        html = None

    if not html and not paivita_valimuisti:
        norm_url = normalisoi_url(aloitus_url)
        for avain in (aloitus_url, norm_url):
            merkinta = valimuisti.get(avain)
            if isinstance(merkinta, dict) and "html" in merkinta:
                html = merkinta["html"]
                break

    if not html:
        return None, tuore_etusivu_haettu

    soup = BeautifulSoup(html, "html.parser")
    nav_alueet = soup.select(
        "nav.navigation, nav.pagination, .nav-links, .pagination, .wp-pagenavi"
    )
    linkit = []
    for alue in nav_alueet:
        linkit.extend(a.get("href", "") for a in alue.find_all("a", href=True))

    if not linkit:
        linkit = [a.get("href", "") for a in soup.find_all("a", href=True)]

    numerot = []
    for href in linkit:
        m = SIVU_NUMERO_KAAVA.search(href)
        if m:
            numerot.append(int(m.group(1)))

    maara = max(numerot) if numerot else None
    return maara, tuore_etusivu_haettu

def normalisoi_tiedostonimi_osa(teksti):
    kaannos = str.maketrans({"ä": "a", "ö": "o", "å": "a"})
    siisti = teksti.lower().translate(kaannos)
    return re.sub(r"[^a-z0-9]+", "_", siisti).strip("_")


def tee_tiedostonimi_tunnisteella(polku, tunniste):
    p = Path(polku)
    siisti = normalisoi_tiedostonimi_osa(tunniste)
    if not siisti:
        return str(p)
    return str(p.with_name(f"{p.stem}_{siisti}{p.suffix}"))

def jasenna_argumentit():
    def positiivinen_kokonaisluku(arvo):
        try:
            luku = int(arvo)
        except ValueError as e:
            raise argparse.ArgumentTypeError("arvon tulee olla kokonaisluku") from e
        if luku < 1:
            raise argparse.ArgumentTypeError("arvon tulee olla vähintään 1")
        return luku

    def ei_tyhja_nimi(arvo):
        arvo = arvo.strip()
        if not arvo:
            raise argparse.ArgumentTypeError("nimi ei saa olla tyhjä")
        return arvo

    def ei_negatiivinen_kokonaisluku(arvo):
        try:
            luku = int(arvo)
        except ValueError as e:
            raise argparse.ArgumentTypeError("arvon tulee olla kokonaisluku") from e
        if luku < 0:
            raise argparse.ArgumentTypeError("arvon tulee olla vähintään 0")
        return luku

    kaytto_esimerkit = """esimerkit:
  python laske_kanssajuoksijat.py
  python laske_kanssajuoksijat.py --kaikki-sivut --nimi-tunniste
  python laske_kanssajuoksijat.py --etunimi Petri --sukunimi Juuti --nimi-tunniste
  python laske_kanssajuoksijat.py -n 10 --debug-poikkeukset --debug-tekstit
"""
    parser = argparse.ArgumentParser(
        prog="laske_kanssajuoksijat.py",
        usage="%(prog)s [asetukset]",
        description="Laskee kohdejuoksijan Top 10 kanssajuoksijat ja kisat Juoksija.fi-arkistosta.",
        epilog=kaytto_esimerkit,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-n",
        "--max-sivut",
        type=positiivinen_kokonaisluku,
        default=OLETUS_MAX_ARKISTOSIVUT,
        help=f"Läpikäytävien arkistosivujen enimmäismäärä (oletus: {OLETUS_MAX_ARKISTOSIVUT})",
    )
    parser.add_argument(
        "--kaikki-sivut",
        action="store_true",
        help="Lue kaikki navigaatiossa ilmoitetut arkistosivut.",
    )
    parser.add_argument(
        "--paivita-valimuisti",
        action="store_true",
        help="Ohita välimuisti ja lataa sivut uudelleen Juoksija.fi-palvelusta.",
    )
    parser.add_argument(
        "--valimuistin-max-paivaa",
        type=ei_negatiivinen_kokonaisluku,
        default=OLETUS_VALIMUISTIN_TAYTE,
        help=f"Ladataan vanhempi välimuistisivu uudelleen (oletus: {OLETUS_VALIMUISTIN_TAYTE}, 0=ei vanhenemistaarkistusta).",
    )
    parser.add_argument(
        "--debug-poikkeukset",
        action="store_true",
        help="Tulosta poikkeuslistan sivujen osiot ja kohdejuoksijan osumat.",
    )
    parser.add_argument(
        "--debug-tekstit",
        action="store_true",
        help="Tulosta --debug-poikkeukset-ajossa myös kunkin osion koko teksti.",
    )
    parser.add_argument(
        "--etunimi",
        type=ei_tyhja_nimi,
        default=OMA_ETUNIMI,
        help=f"Kohdejuoksijan etunimi (oletus: {OMA_ETUNIMI})",
    )
    parser.add_argument(
        "--sukunimi",
        type=ei_tyhja_nimi,
        default=OMA_SUKUNIMI,
        help=f"Kohdejuoksijan sukunimi (oletus: {OMA_SUKUNIMI})",
    )
    parser.add_argument(
        "--nimi-tunniste",
        action="store_true",
        help="Liitä kohdejuoksijan nimi CSV-tulostiedostojen nimiin, jotta eri ajot eivät ylikirjoita toisiaan.",
    )
    return parser.parse_args()


def normalisoi_url(url):
    """Normalisoi URL-osoitteen poikkeushakua varten (skeema, host, polun kauttaviiva)."""
    if not url:
        return ""
    p = urlparse(url.strip())
    scheme = (p.scheme or "https").lower()
    netloc = p.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = re.sub(r"/+", "/", p.path).rstrip("/") + "/"
    return urlunparse((scheme, netloc, path, "", "", ""))


def lataa_json_sanakirja(polku):
    p = Path(polku)
    if not p.exists():
        return {}
    try:
        with p.open("r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
            print(f"Varoitus: {p} ei sisällä JSON-objektia; käytetään tyhjää sanakirjaa.")
            return {}
    except json.JSONDecodeError as e:
        print(f"Varoitus: {p} ei ole kelvollista JSON-dataa ({e.msg}); käytetään tyhjää sanakirjaa.")
        return {}
    except OSError as e:
        print(f"Varoitus: {p} ei ole luettavissa: {e}; käytetään tyhjää sanakirjaa.")
        return {}


def lataa_poikkeukset(polku):
    raaka = lataa_json_sanakirja(polku)
    normalisoitu = {}
    tuetut_tilat = {"pvm_klo", "paivamaaraotsikot"}
    for url, asetus in raaka.items():
        avain = normalisoi_url(url)
        if avain:
            if not isinstance(asetus, dict):
                print(f"Varoitus: poikkeuksen {avain} asetuksen tulee olla JSON-objekti; ohitetaan.")
                continue
            tila = asetus.get("tila")
            if tila not in tuetut_tilat:
                print(
                    f"Varoitus: poikkeuksen {avain} tila '{tila}' ei ole tuettu; "
                    "käytetään oletusjäsennystä."
                )
                continue
            normalisoitu[avain] = {"tila": tila}
    return normalisoitu


def tallenna_valimuisti(polku, valimuisti):
    p = Path(polku)
    tmp = p.with_suffix(".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(valimuisti, f, ensure_ascii=False)
        tmp.replace(p)
    except OSError as e:
        print(f"Virhe: välimuistin {p} tallennus epäonnistui: {e}")
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def valimuistisivu_on_tuore(merkinta, max_paivaa):
    if max_paivaa <= 0:
        return True
    if not isinstance(merkinta, dict):
        return False
    haettu = merkinta.get("haettu")
    if not haettu:
        return True
    try:
        haettu_aika = datetime.datetime.fromisoformat(haettu)
        if haettu_aika.tzinfo is None:
            haettu_aika = haettu_aika.replace(tzinfo=datetime.timezone.utc)
        ika = datetime.datetime.now(datetime.timezone.utc) - haettu_aika
        return ika <= datetime.timedelta(days=max_paivaa)
    except (TypeError, ValueError):
        return True


def hae_sivu_html(
    url,
    valimuisti,
    paivita=False,
    viive=0.3,
    valimuistin_max_paivaa=OLETUS_VALIMUISTIN_TAYTE,
):
    """Hakee sivun HTML:n välimuistista tai verkosta. Palauttaa (html, tuli_valimuistista)."""
    norm_url = normalisoi_url(url)
    if not paivita:
        for avain in (url, norm_url):
            if avain in valimuisti:
                merkinta = valimuisti[avain]
                if (
                    isinstance(merkinta, dict)
                    and "html" in merkinta
                    and valimuistisivu_on_tuore(merkinta, valimuistin_max_paivaa)
                ):
                    return merkinta["html"], True

    viimeisin_virhe = None
    for yritys in range(1, OLETUS_HTTP_YRITYKSET + 1):
        try:
            vastaus = requests.get(url, headers=HEADERS, timeout=20)
            if vastaus.status_code in (429, 500, 502, 503, 504) and yritys < OLETUS_HTTP_YRITYKSET:
                retry_after = vastaus.headers.get("Retry-After")
                try:
                    odotus = float(retry_after) if retry_after is not None else 1.0 * (2 ** (yritys - 1))
                except (TypeError, ValueError):
                    odotus = 1.0 * (2 ** (yritys - 1))
                odotus = min(max(odotus, 0.0), 10.0)
                if odotus:
                    time.sleep(odotus)
                continue
            vastaus.raise_for_status()
        except requests.RequestException as e:
            viimeisin_virhe = e
            vastaus = getattr(e, "response", None)
            status = getattr(vastaus, "status_code", None)
            if status is not None and status not in (429, 500, 502, 503, 504):
                break
            if status == 429:
                retry_after = vastaus.headers.get("Retry-After")
                try:
                    odotus = float(retry_after) if retry_after is not None else 1.0 * (2 ** (yritys - 1))
                except (TypeError, ValueError):
                    odotus = 1.0 * (2 ** (yritys - 1))
                odotus = min(max(odotus, 0.0), 10.0)
            else:
                odotus = min(1.0 * (2 ** (yritys - 1)), 10.0)
            if yritys < OLETUS_HTTP_YRITYKSET and odotus:
                time.sleep(odotus)
            if yritys >= OLETUS_HTTP_YRITYKSET:
                break
        else:
            html = vastaus.text
            valimuisti[norm_url] = {
                "html": html,
                "haettu": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
            if viive > 0:
                time.sleep(viive)
            return html, False

    if viimeisin_virhe:
        raise viimeisin_virhe
    return None, False


def onko_validi_pvm(pv, kk, vv=None):
    if not (1 <= kk <= 12):
        return False
    if not (1 <= pv <= 31):
        return False

    if vv is not None:
        try:
            datetime.date(int(vv), int(kk), int(pv))
            return True
        except (ValueError, TypeError):
            return False

    if kk == 2 and pv > 29:
        return False
    if kk in (4, 6, 9, 11) and pv > 30:
        return False
    return True


def lue_nimet_csvsta(tiedostopolku, kohde_etunimi=OMA_ETUNIMI, kohde_sukunimi=OMA_SUKUNIMI):
    """Lukee etunimen (sarake C = indeksi 2) ja sukunimen (sarake D = indeksi 3)."""
    juoksijat = []

    for koodaus in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(tiedostopolku, mode="r", encoding=koodaus, newline="") as f:
                nayte = f.read(2048)
                f.seek(0)
                erotin = ";" if nayte.count(";") > nayte.count(",") else ","
                lukija = csv.reader(f, delimiter=erotin)

                for rivi in lukija:
                    if len(rivi) < 4:
                        continue
                    etunimi = rivi[2].strip()
                    sukunimi = rivi[3].strip()

                    if not etunimi or not sukunimi:
                        continue
                    if etunimi.lower() in ("etunimi", "first name"):
                        continue

                    if (
                        etunimi.lower() == kohde_etunimi.lower()
                        and sukunimi.lower() == kohde_sukunimi.lower()
                    ):
                        continue

                    juoksijat.append((etunimi, sukunimi))
            break
        except UnicodeDecodeError:
            juoksijat = []
            continue

    return list(dict.fromkeys(juoksijat))

def onko_yksittainen_tulossivu(url):
    """Hyväksyy vain /tulokset-kisat/<kisan-nimi>/ -tason yksittäiset kisat."""
    parsed = urlparse(url)
    if "juoksija.fi" not in parsed.netloc.lower():
        return False

    osat = parsed.path.strip("/").split("/")
    if len(osat) < 2 or osat[0] != "tulokset-kisat":
        return False
    if osat[1] == "page":
        return False
    return True


def hae_tulossivujen_linkit(
    max_sivut,
    valimuisti,
    paivita_valimuisti,
    valimuistin_max_paivaa=OLETUS_VALIMUISTIN_TAYTE,
):
    """Kerää yksittäisten kisojen URL-osoitteet tulosarkistosivuilta."""
    linkit = set()
    for sivu_nro in range(1, max_sivut + 1):
        url = TULOSARKISTO_URL.format(sivu_nro)
        print(f"Haetaan arkistosivua {sivu_nro}/{max_sivut}: {url}")
        try:
            html, _ = hae_sivu_html(
                url,
                valimuisti,
                paivita=paivita_valimuisti,
                viive=0.5,
                valimuistin_max_paivaa=valimuistin_max_paivaa,
            )
            if not html:
                print(f"  Sivun {sivu_nro} haku pysähtyi tai epäonnistui.")
                break

            soup = BeautifulSoup(html, "html.parser")
            for a in soup.find_all("a", href=True):
                href = a["href"].split("#")[0].split("?")[0]
                norm_href = normalisoi_url(href)
                if onko_yksittainen_tulossivu(norm_href):
                    linkit.add(norm_href)
        except requests.RequestException as e:
            print(f"  Virhe sivulla {sivu_nro}: {e}")

    return sorted(linkit)


def poimi_artikkelin_teksti(soup):
    """Hakee ensisijaisesti varsinaisen artikkelisisällön rivinvaihdot säilyttäen."""
    artikkeli = (
        soup.select_one("article .entry-content")
        or soup.select_one("article .post-content")
        or soup.select_one("article")
        or soup.body
    )
    if not artikkeli:
        return ""
    for tag in artikkeli.select(
        "nav, aside, footer, script, style, noscript, form,"
        " .sharedaddy, .jp-relatedposts, .comments-area,"
        " .cmplz-cookiebanner, .wpp-list"
    ):
        tag.decompose()
    return artikkeli.get_text("\n", strip=True)


def poimi_otsikko(soup, url):
    h1 = soup.select_one("article h1") or soup.find("h1")
    if h1:
        return " ".join(h1.get_text(" ", strip=True).split())
    return url


def jaa_tuloslohkoihin(artikkeli_teksti_raaka):
    """
    Jakaa pitkän tulossivun useammaksi osioksi, jos tekstissä havaitaan
    useita '1.'-alkuisia tuloslistoja tai toistuvia kisa-/lähtöotsikoita.
    """
    rivit = [r.strip() for r in artikkeli_teksti_raaka.splitlines() if r.strip()]
    if not rivit:
        return [("koko sivu", "")]

    osiot = []
    nykyinen_nimi = "osio 1"
    nykyiset_rivit = []
    sijoitus_ykkosia = 0
    lohko_nro = 1

    for rivi in rivit:
        on_ykkonen = SIJOITUS_YKKONEN_KAAVA.match(rivi) is not None
        on_otsikko = (
            len(rivi) <= 90
            and OSIO_OTSIKKO_KAAVA.match(rivi) is not None
            and not SARJA_RIVI_KAAVA.match(rivi)
            and not rivi.endswith(".")
        )

        if on_ykkonen and sijoitus_ykkosia >= 1 and len(nykyiset_rivit) >= 5:
            osiot.append((nykyinen_nimi, "\n".join(nykyiset_rivit)))
            lohko_nro += 1
            nykyinen_nimi = f"lähtö {lohko_nro}"
            nykyiset_rivit = []
            sijoitus_ykkosia = 0
        elif on_otsikko and len(nykyiset_rivit) >= 15 and nykyinen_nimi != rivi:
            osiot.append((nykyinen_nimi, "\n".join(nykyiset_rivit)))
            lohko_nro += 1
            nykyinen_nimi = rivi
            nykyiset_rivit = []
            sijoitus_ykkosia = 0

        if on_ykkonen:
            sijoitus_ykkosia += 1

        nykyiset_rivit.append(rivi)

    if nykyiset_rivit:
        osiot.append((nykyinen_nimi, "\n".join(nykyiset_rivit)))

    return osiot if len(osiot) > 1 else [("koko sivu", "\n".join(rivit))]


def jaa_paivamaaraotsikoilla(artikkeli_teksti_raaka):
    """
    Jakaa tekstin osioihin, joista jokainen alkaa otsikkorivillä, jossa on validi
    päivämäärä (pp.kk.vvvv tai viikonpäivä pp.kk.).
    """
    rivit = [r.strip() for r in artikkeli_teksti_raaka.splitlines() if r.strip()]
    if not rivit:
        return [("koko sivu", "")]

    osiot = []
    nykyinen_otsikko = None
    nykyiset_rivit = []

    for rivi in rivit:
        if AIKA_KAAVA.search(rivi):
            nykyiset_rivit.append(rivi)
            continue

        m = OTSIKKO_PVM_KAAVA.match(rivi) if len(rivi) <= 100 else None
        if m:
            pv = int(m.group("pv_a") or m.group("pv_b"))
            kk = int(m.group("kk_a") or m.group("kk_b"))
            vv_str = m.group("vv_a") or m.group("vv_b")
            vv = int(vv_str) if vv_str else None
            if onko_validi_pvm(pv, kk, vv):
                if nykyiset_rivit:
                    osiot.append((nykyinen_otsikko or "alku", "\n".join(nykyiset_rivit)))
                    nykyiset_rivit = []
                nykyinen_otsikko = rivi

        nykyiset_rivit.append(rivi)

    if nykyiset_rivit:
        osiot.append((nykyinen_otsikko or "koko sivu", "\n".join(nykyiset_rivit)))

    return osiot if len(osiot) > 1 else [("koko sivu", "\n".join(rivit))]


OTSIKKO_PVM_KLO_KAAVA = re.compile(
    r"(?P<pv>0?[1-9]|[12][0-9]|3[01])\.(?P<kk>0?[1-9]|1[0-2])\.(?P<vv>\d{4})"
    r"\s+klo\.?\s+(?P<hh>[0-9]|1[0-9]|2[0-3])(?:[:.]\d{2})?(?:[\s–—\-:|,.)]|$)",
    re.IGNORECASE,
)


def jaa_pvm_klo_otsikoilla(artikkeli_teksti_raaka):
    """
    Jakaa tekstin osioihin, joista jokainen alkaa otsikkorivillä,
    jolla esiintyy päivämäärä ja kellonaika muodossa 'd.m.yyyy klo h'
    (myös etunollalliset muodot ja valinnainen :mm / .mm).
    """
    rivit = [r.strip() for r in artikkeli_teksti_raaka.splitlines() if r.strip()]
    if not rivit:
        return [("koko sivu", "")]

    osiot = []
    nykyinen_otsikko = None
    nykyiset_rivit = []

    for rivi in rivit:
        if AIKA_KAAVA.search(rivi) and len(rivi) > 120:
            nykyiset_rivit.append(rivi)
            continue

        m = OTSIKKO_PVM_KLO_KAAVA.search(rivi) if len(rivi) <= 160 else None
        if m:
            pv = int(m.group("pv"))
            kk = int(m.group("kk"))
            vv = int(m.group("vv"))
            if onko_validi_pvm(pv, kk, vv):
                if nykyiset_rivit:
                    osiot.append((nykyinen_otsikko or "alku", "\n".join(nykyiset_rivit)))
                    nykyiset_rivit = []
                nykyinen_otsikko = rivi

        nykyiset_rivit.append(rivi)

    if nykyiset_rivit:
        osiot.append((nykyinen_otsikko or "koko sivu", "\n".join(nykyiset_rivit)))

    return osiot if len(osiot) > 1 else [("koko sivu", "\n".join(rivit))]

def valitse_osiot(url, raaka_teksti, poikkeukset):
    """Palauttaa (osiot, tila, kaytettiin_poikkeusta) normalisoidun URL-haun avulla."""
    norm_url = normalisoi_url(url)
    asetus = poikkeukset.get(norm_url)
    tila = asetus.get("tila") if isinstance(asetus, dict) else None

    if tila == "pvm_klo":
        return jaa_pvm_klo_otsikoilla(raaka_teksti), tila, True
    if tila == "paivamaaraotsikot":
        return jaa_paivamaaraotsikoilla(raaka_teksti), tila, True
    return jaa_tuloslohkoihin(raaka_teksti), tila or "oletus", False


def _tee_nimi_kaava(nimi):
    """Tekee regex-kaavan, jossa pisteet (esim. toisen etunimen alkukirjaimessa) ovat valinnaisia."""
    osat = nimi.lower().strip().split()
    kaava_osat = []
    for osa in osat:
        if osa.endswith("."):
            kaava_osat.append(re.escape(osa[:-1]) + r"\.?")
        else:
            kaava_osat.append(re.escape(osa) + r"\.?")
    return r"\s+".join(kaava_osat)


def nimi_loytyy_tekstista(teksti_lower, etunimi, sukunimi):
    """
    Tarkistaa sanarajoilla:
    - etu + suku (esim. Petri S. Juuti / Petri S Juuti)
    - suku + etu (esim. Juuti Petri S. / Juuti Petri S)
    - suku + välikirjain + varsinainen etunimi (esim. Juuti S Petri)
    """
    etu = _tee_nimi_kaava(etunimi)
    suku = _tee_nimi_kaava(sukunimi)
    vali = r"(?:\s+[a-zåäö]\.?)?"

    kaavat = [
        rf"(?<!\w)(?:{etu}{vali}\s+{suku}|{suku}{vali}\s+{etu})(?!\w)"
    ]

    # Jos CSV:n etunimi-sarakkeessa on useampi osa (esim. "Petri S."),
    # sallitaan myös muoto "Sukunimi S. Petri" / "Sukunimi S Petri"
    etu_osat = etunimi.lower().strip().split()
    if len(etu_osat) >= 2:
        paa_etu = _tee_nimi_kaava(etu_osat[0])
        loput = _tee_nimi_kaava(" ".join(etu_osat[1:]))
        kaavat.append(rf"(?<!\w){suku}\s+{loput}\s+{paa_etu}(?!\w)")
        kaavat.append(rf"(?<!\w){paa_etu}\s+{suku}(?!\w)")  # varavaihtoehto jos kirjain puuttuu kokonaan

    return any(re.search(k, teksti_lower) is not None for k in kaavat)

def poimi_kelvolliset_paivamaarat(teksti):
    """
    Palauttaa kalenterikelpoiset p.k.(-vvvv)-päivämäärät suodattaen tulosajat pois.
    Vaati eri päivämääriä eri riveiltä, jotta saman rivin yömaraton-parit eivät laukaise.
    """
    rivit_ja_pvmt = []
    kaikki_pvmt = set()

    for rivi in teksti.splitlines():
        if AIKA_KAAVA.search(rivi):
            continue
        rivin_pvmt = set()
        for m in PVM_KAAVA.finditer(rivi):
            pv = int(m.group("pv"))
            kk = int(m.group("kk"))
            vv_str = m.group("vv")
            vv = int(vv_str) if vv_str and len(vv_str) == 4 else None
            if not onko_validi_pvm(pv, kk, vv):
                continue
            avain = f"{pv}.{kk}.{vv_str}" if vv_str else f"{pv}.{kk}"
            rivin_pvmt.add(avain)
            kaikki_pvmt.add(avain)

        if rivin_pvmt:
            rivit_ja_pvmt.append(rivin_pvmt)

    eri_riveilla_pvmt = {
        pvm
        for i, pvmt_i in enumerate(rivit_ja_pvmt)
        for pvm in pvmt_i
        if any(pvm not in pvmt_j for j, pvmt_j in enumerate(rivit_ja_pvmt) if i != j)
    }

    if len(eri_riveilla_pvmt) >= 2:
        return eri_riveilla_pvmt
    if len(kaikki_pvmt) <= 1:
        return set(kaikki_pvmt)
    return set()


def arvioi_monimaraton_sivu(url, otsikko, artikkeli_teksti_raaka, osiot):
    """Palauttaa lokitietueen vain, kun sivulla on vahvoja viitteitä useammasta kisasta."""
    lohkoja = len(osiot)
    rivit = [r.strip() for r in artikkeli_teksti_raaka.splitlines() if r.strip()]
    ykkosia = sum(1 for r in rivit if SIJOITUS_YKKONEN_KAAVA.match(r))
    eri_paivamaarat = poimi_kelvolliset_paivamaarat(artikkeli_teksti_raaka)
    moniosa_osumat = sorted({m.lower() for m in MONIOSA_KAAVA.findall(artikkeli_teksti_raaka)})
    maraton_osumia = len(MARATON_SANA_KAAVA.findall(artikkeli_teksti_raaka))
    sarja_riveja = sum(1 for r in rivit if SARJA_RIVI_KAAVA.match(r))

    vahvat_pisteet = 0
    syyt = []

    if len(eri_paivamaarat) >= 2:
        vahvat_pisteet += 2
        syyt.append(f"{len(eri_paivamaarat)} eri päivämäärää")

    if moniosa_osumat:
        vahvat_pisteet += 2
        syyt.append("moniosa-avainsanat: " + ", ".join(moniosa_osumat[:4]))

    if ykkosia >= 3 and ykkosia > sarja_riveja:
        vahvat_pisteet += 1
        syyt.append(f"{ykkosia} kpl '1.'-listoja")

    if lohkoja >= 2 and vahvat_pisteet >= 1:
        syyt.append(f"jaettu {lohkoja} osioon")

    if maraton_osumia >= 8 and vahvat_pisteet >= 2:
        syyt.append(f"'maraton' {maraton_osumia}x")

    if vahvat_pisteet < 2:
        return None

    return {
        "otsikko": otsikko,
        "url": url,
        "lohkoja": lohkoja,
        "maraton_osumia": maraton_osumia,
        "syyt": "; ".join(syyt),
    }


def tulosta_debug_poikkeukset(
    url,
    otsikko,
    tila,
    osiot,
    kohde_etunimi=OMA_ETUNIMI,
    kohde_sukunimi=OMA_SUKUNIMI,
    juoksijat=None,
    nayta_tekstit=False,
):
    """Tulostaa poikkeussivun osiojaon, kohdejuoksijan osumat ja haluttaessa osioiden tekstit."""
    print(f"\n[DEBUG POIKKEUS] {otsikko}")
    print(f"  URL: {url} | tila={tila} | osioita={len(osiot)}")
    for idx, (nimi, teksti) in enumerate(osiot, start=1):
        teksti_lower = " ".join(teksti.lower().split())
        kohde_osuma = nimi_loytyy_tekstista(
            teksti_lower, kohde_etunimi, kohde_sukunimi
        )
        kohde_nimi = f"{kohde_etunimi} {kohde_sukunimi}"
        print(
            f"    {idx}. {kohde_nimi}={str(kohde_osuma):<5} | "
            f"{len(teksti):6d} merkkiä | {nimi[:90]}"
        )
        if juoksijat and kohde_osuma:
            loytyneet = [
                f"{etu} {suku}"
                for etu, suku in juoksijat
                if nimi_loytyy_tekstista(teksti_lower, etu, suku)
            ]
            print(f"       Tunnistetut ({len(loytyneet)}): {', '.join(loytyneet)}")
        if nayta_tekstit:
            print(f"       --- TEKSTI ALKAA (osio {idx}) ---")
            print(teksti)
            print(f"       --- TEKSTI PÄÄTTYY (osio {idx}) ---")

def tallenna_top10_juoksijat_csv(top10, tiedostopolku):
    with open(tiedostopolku, mode="w", encoding="utf-8-sig", newline="") as f:
        kirjoittaja = csv.writer(f, delimiter=";")
        kirjoittaja.writerow(["Sija", "Nimi", "Yhteiset kisat"])
        for sija, (nimi, maara) in enumerate(top10, start=1):
            kirjoittaja.writerow([sija, nimi, maara])


def tallenna_top10_kisat_csv(top10_kisat, tiedostopolku):
    with open(tiedostopolku, mode="w", encoding="utf-8-sig", newline="") as f:
        kirjoittaja = csv.writer(f, delimiter=";")
        kirjoittaja.writerow(["Sija", "Kisa", "Kanssajuoksijoita", "URL"])
        for sija, (url, kisan_nimi, maara) in enumerate(top10_kisat, start=1):
            kirjoittaja.writerow([sija, kisan_nimi, maara, url])


def tallenna_monimaraton_loki(loki, tiedostopolku):
    with open(tiedostopolku, mode="w", encoding="utf-8-sig", newline="") as f:
        kirjoittaja = csv.writer(f, delimiter=";")
        kirjoittaja.writerow(["Kisa", "Lohkoja", "Maraton-mainintoja", "Syyt", "URL"])
        for r in loki:
            kirjoittaja.writerow(
                [r["otsikko"], r["lohkoja"], r["maraton_osumia"], r["syyt"], r["url"]]
            )


def muotoile_keskiarvo(kokonaisaika_s, maara):
    if maara <= 0:
        return "ei näytteitä"
    return f"{kokonaisaika_s / maara:.3f} s ({maara} sivua)"


def main():
    kokonais_alku = time.perf_counter()
    args = jasenna_argumentit()
    if not args.kaikki_sivut and args.max_sivut < 1:
        print("Virhe: --max-sivut-arvon tulee olla vähintään 1 (tai käytä --kaikki-sivut).")
        print("Aja: python laske_kanssajuoksijat.py --help")
        return
    kohde_etunimi = args.etunimi.strip()
    kohde_sukunimi = args.sukunimi.strip()

    if args.nimi_tunniste:
        tunniste = f"{kohde_etunimi}_{kohde_sukunimi}"
        tulos_csv = tee_tiedostonimi_tunnisteella(TULOS_CSV, tunniste)
        kisat_csv = tee_tiedostonimi_tunnisteella(KISAT_CSV, tunniste)
        monimaraton_csv = tee_tiedostonimi_tunnisteella(MONIMARATON_LOKI_CSV, tunniste)
    else:
        tulos_csv = TULOS_CSV
        kisat_csv = KISAT_CSV
        monimaraton_csv = MONIMARATON_LOKI_CSV
        
    print(f"Luetaan nimet tiedostosta: {CSV_TIEDOSTO} (kohde: {kohde_etunimi} {kohde_sukunimi})")
    juoksijat = lue_nimet_csvsta(CSV_TIEDOSTO, kohde_etunimi, kohde_sukunimi)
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

    juoksijalaskuri = Counter()
    omat_kisat = []
    monimaraton_loki = []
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
            html, tuli_valimuistista = hae_sivu_html(
                norm_url,
                valimuisti,
                paivita=args.paivita_valimuisti,
                viive=0.3,
                valimuistin_max_paivaa=args.valimuistin_max_paivaa,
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
                    omat_kisat.append((norm_url, kisan_nimi, kisan_kanssajuoksijat))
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

    top10_juoksijat = sorted(
        juoksijalaskuri.items(),
        key=lambda x: (-x[1], x[0].casefold()),
    )[:10]
    top10_kisat = sorted(
        omat_kisat,
        key=lambda x: (-x[2], x[1].casefold(), x[0]),
    )[:10]

    print("\n" + "=" * 60)
    print(f"Läpikäytyjä omia kisaosioita: {len(omat_kisat)}")
    print("TOP 10 KANSSAJUOKSIJAT (kaikki matkat):")
    print("=" * 60)
    for sija, (nimi, maara) in enumerate(top10_juoksijat, start=1):
        print(f"{sija:2d}. {nimi:<28} {maara} yhteistä kisaa")

    print("\n" + "=" * 60)
    print("TOP 10 KISAT (eniten 100+ kanssajuoksijoita):")
    print("=" * 60)
    for sija, (url, kisan_nimi, maara) in enumerate(top10_kisat, start=1):
        print(f"{sija:2d}. {maara:3d} juoksijaa | {kisan_nimi}")
        print(f"    {url}")

    tallenna_top10_juoksijat_csv(top10_juoksijat, tulos_csv)
    tallenna_top10_kisat_csv(top10_kisat, kisat_csv)
    print(f"\nTulokset tallennettu: {tulos_csv} ja {kisat_csv}")

    if monimaraton_loki:
        tallenna_monimaraton_loki(monimaraton_loki, monimaraton_csv)
        print("\n" + "=" * 60)
        print(f"MAHDOLLISET MONIMARATONSIVUT ({len(monimaraton_loki)} kpl):")
        print("=" * 60)
        for r in monimaraton_loki:
            print(f"- {r['otsikko']} [{r['syyt']}]")
            print(f"  {r['url']}")
        print(f"\nLoki tallennettu: {monimaraton_csv}")

    kokonaisaika_s = time.perf_counter() - kokonais_alku
    print("\n" + "=" * 60)
    print("AIKAMITTAUKSET:")
    print("=" * 60)
    print(f"Kokonaisaika:                          {kokonaisaika_s:.3f} s")
    print(f"Välimuistista / sivu (keskiarvo):      {muotoile_keskiarvo(cache_aika_s, cache_sivuja)}")
    print(f"Verkosta / sivu (keskiarvo):           {muotoile_keskiarvo(verkko_aika_s, verkko_sivuja)}")


if __name__ == "__main__":
    main()