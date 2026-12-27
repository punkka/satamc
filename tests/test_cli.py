import contextlib
import io
import sys
import unittest
from unittest.mock import patch

from satamc_cli import parse_arguments


class CliTests(unittest.TestCase):
    def test_parses_target_and_cache_options(self):
        with patch.object(
            sys,
            "argv",
            [
                "laske_kanssajuoksijat.py",
                "--max-sivut",
                "7",
                "--valimuistin-max-paivaa",
                "14",
                "--etunimi",
                " Ada ",
                "--sukunimi",
                " Runner ",
                "--nimi-tunniste",
            ],
        ):
            args = parse_arguments(5, 30, "Veikko", "Punkka")
        self.assertEqual(args.max_sivut, 7)
        self.assertEqual(args.valimuistin_max_paivaa, 14)
        self.assertEqual(args.etunimi, "Ada")
        self.assertEqual(args.sukunimi, "Runner")
        self.assertTrue(args.nimi_tunniste)

    def test_rejects_invalid_page_count_and_empty_name(self):
        for option, value in (("--max-sivut", "0"), ("--etunimi", " ")):
            with self.subTest(option=option), patch.object(
                sys, "argv", ["script.py", option, value]
            ):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as raised:
                        parse_arguments(5, 30, "Veikko", "Punkka")
                self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
