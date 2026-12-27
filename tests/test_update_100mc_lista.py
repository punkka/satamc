import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from update_100mc_lista import main, parse_runner_list, write_runner_list


class UpdateRunnerListTests(unittest.TestCase):
    def test_parses_expected_format_and_counts_named_runners(self):
        csv_text = (
            "Sijoitus,Naiset,Etunimi,Sukunimi,Määrä\n"
            "Place,Woman,First name,Last name,No of M/U\n"
            "1.,,Ada,Runner,150\n"
            "2.,,Bert,Runner,120\n"
            "300,,,,\n"
        )

        rows, runner_count = parse_runner_list(csv_text)

        self.assertEqual(len(rows), 5)
        self.assertEqual(runner_count, 2)

    def test_rejects_unexpected_header_and_empty_runner_list(self):
        with self.assertRaisesRegex(ValueError, "sarakkeet"):
            parse_runner_list("Name,Place,First,Last\nAda,1,Mika,Runner\n")
        with self.assertRaisesRegex(ValueError, "yhtään juoksijaa"):
            parse_runner_list(
                "Sijoitus,Naiset,Etunimi,Sukunimi\n"
                "Place,Woman,First name,Last name\n"
                "1.,,,\n"
            )

    def test_writes_utf8_bom_csv_atomically(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "100mcLista.csv"
            rows = [
                ["Sijoitus", "Naiset", "Etunimi", "Sukunimi"],
                ["Place", "Woman", "First name", "Last name"],
                ["1.", "", "Mika", "Bäckström"],
            ]

            write_runner_list(rows, path)

            self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(
                path.read_text(encoding="utf-8-sig").splitlines(),
                [
                    "Sijoitus,Naiset,Etunimi,Sukunimi",
                    "Place,Woman,First name,Last name",
                    "1.,,Mika,Bäckström",
                ],
            )
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_failed_replace_preserves_existing_csv_and_cleans_temporary_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "100mcLista.csv"
            path.write_text("previous list", encoding="utf-8")

            with patch.object(Path, "replace", side_effect=OSError("disk error")):
                with self.assertRaisesRegex(OSError, "disk error"):
                    write_runner_list([["new", "list"]], path)

            self.assertEqual(path.read_text(encoding="utf-8"), "previous list")
            self.assertEqual(list(Path(directory).glob("*.tmp")), [])

    def test_dry_run_does_not_write_the_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "100mcLista.csv"
            with patch("update_100mc_lista.CSV_PATH", path):
                with patch(
                    "update_100mc_lista.download_runner_list",
                    return_value=([["header"]], 1),
                ):
                    self.assertEqual(main(["--dry-run"]), 0)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
