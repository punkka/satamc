import tempfile
import unittest
from pathlib import Path
from collections import Counter

from satamc_models import MultiMarathonLog, RaceMatch, Runner, RunnerRanking
from satamc_output import (
    filename_with_identifier,
    read_runners,
    write_multi_marathon_log,
    write_top_races,
    write_top_runners,
)
from satamc_ranking import format_average, top_races, top_runners


class OutputAndRankingTests(unittest.TestCase):
    def test_reads_semicolon_utf8_csv_skips_target_and_deduplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runners.csv"
            path.write_text(
                "Sija;Naiset;Etunimi;Sukunimi\n"
                "1;;Ada;Runner\n"
                "2;;Ada;Runner\n"
                "3;;Target;Runner\n"
                "4;;;;\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(
                read_runners(path, "Target", "Runner"),
                [Runner("Ada", "Runner")],
            )

    def test_reads_comma_cp1252_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runners.csv"
            path.write_text(
                "Place,Gender,First name,Last name\n1,,Mika,Bäckström\n",
                encoding="cp1252",
            )
            self.assertEqual(
                read_runners(path, "Target", "Runner"),
                [Runner("Mika", "Bäckström")],
            )

    def test_writes_all_csv_shapes_with_semicolon_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runners_path = root / "runners.csv"
            races_path = root / "races.csv"
            log_path = root / "multi.csv"
            write_top_runners([RunnerRanking(1, "Ada Runner", 3)], runners_path)
            write_top_races([RaceMatch("url", "Race", 2)], races_path)
            write_multi_marathon_log(
                [MultiMarathonLog("Event", "url", 2, 4, "multiple dates")],
                log_path,
            )
            self.assertTrue(runners_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            self.assertEqual(
                runners_path.read_text(encoding="utf-8-sig").splitlines(),
                ["Sija;Nimi;Yhteiset kisat", "1;Ada Runner;3"],
            )
            self.assertEqual(
                races_path.read_text(encoding="utf-8-sig").splitlines()[1],
                "1;Race;2;url",
            )
            self.assertEqual(
                log_path.read_text(encoding="utf-8-sig").splitlines()[1],
                "Event;2;4;multiple dates;url",
            )

    def test_filename_identifier_is_normalized(self):
        self.assertEqual(
            filename_with_identifier("top10.csv", "Jaana Lehtinen"),
            "top10_jaana_lehtinen.csv",
        )
        self.assertEqual(
            filename_with_identifier("top10.csv", "Ää"),
            "top10_aa.csv",
        )

    def test_rankings_have_deterministic_tie_breaks(self):
        self.assertEqual(
            top_runners(Counter({"Zulu": 2, "Ada": 2})),
            [
                RunnerRanking(1, "Ada", 2),
                RunnerRanking(1, "Zulu", 2),
            ],
        )
        races = [
            RaceMatch("z-url", "Zulu Race", 4),
            RaceMatch("a-url", "Alpha Race", 4),
        ]
        self.assertEqual([race.title for race in top_races(races)], ["Alpha Race", "Zulu Race"])
        self.assertEqual(format_average(0, 0), "ei näytteitä")
        self.assertEqual(format_average(1, 2), "0.500 s (2 sivua)")

    def test_runner_ties_share_competition_rank_in_csv(self):
        rankings = top_runners(
            Counter(
                {
                    "First": 10,
                    "Second": 9,
                    "Third": 8,
                    "Markku Lauste": 7,
                    "Pekka Rutanen": 7,
                    "Next": 6,
                }
            )
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runners.csv"
            write_top_runners(rankings, path)

            rows = path.read_text(encoding="utf-8-sig").splitlines()[1:]

        self.assertEqual(
            rows,
            [
                "1;First;10",
                "2;Second;9",
                "3;Third;8",
                "4;Markku Lauste;7",
                "4;Pekka Rutanen;7",
                "6;Next;6",
            ],
        )


if __name__ == "__main__":
    unittest.main()
