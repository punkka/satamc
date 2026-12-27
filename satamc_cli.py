import argparse


def _positive_integer(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("arvon tulee olla kokonaisluku") from error
    if number < 1:
        raise argparse.ArgumentTypeError("arvon tulee olla vähintään 1")
    return number


def _non_negative_integer(value):
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("arvon tulee olla kokonaisluku") from error
    if number < 0:
        raise argparse.ArgumentTypeError("arvon tulee olla vähintään 0")
    return number


def _non_empty_name(value):
    value = value.strip()
    if not value:
        raise argparse.ArgumentTypeError("nimi ei saa olla tyhjä")
    return value


def parse_arguments(
    default_pages: int,
    default_cache_days: int,
    default_first_name: str,
    default_last_name: str,
) -> argparse.Namespace:
    examples = """esimerkit:
  python laske_kanssajuoksijat.py
  python laske_kanssajuoksijat.py --kaikki-sivut --nimi-tunniste
  python laske_kanssajuoksijat.py --etunimi Petri --sukunimi Juuti --nimi-tunniste
  python laske_kanssajuoksijat.py -n 10 --debug-poikkeukset --debug-tekstit
"""
    parser = argparse.ArgumentParser(
        prog="laske_kanssajuoksijat.py",
        usage="%(prog)s [asetukset]",
        description="Laskee kohdejuoksijan Top 10 kanssajuoksijat ja kisat Juoksija.fi-arkistosta.",
        epilog=examples,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-n",
        "--max-sivut",
        type=_positive_integer,
        default=default_pages,
        help=f"Läpikäytävien arkistosivujen enimmäismäärä (oletus: {default_pages})",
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
        type=_non_negative_integer,
        default=default_cache_days,
        help=(
            "Ladataan vanhempi välimuistisivu uudelleen "
            f"(oletus: {default_cache_days}, 0=ei vanhenemistaarkistusta)."
        ),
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
        type=_non_empty_name,
        default=default_first_name,
        help=f"Kohdejuoksijan etunimi (oletus: {default_first_name})",
    )
    parser.add_argument(
        "--sukunimi",
        type=_non_empty_name,
        default=default_last_name,
        help=f"Kohdejuoksijan sukunimi (oletus: {default_last_name})",
    )
    parser.add_argument(
        "--nimi-tunniste",
        action="store_true",
        help="Liitä kohdejuoksijan nimi CSV-tulostiedostojen nimiin, jotta eri ajot eivät ylikirjoita toisiaan.",
    )
    return parser.parse_args()
