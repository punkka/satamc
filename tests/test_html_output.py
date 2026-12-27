import tempfile
import unittest
from pathlib import Path

from satamc_html_output import write_html_reports
from satamc_models import MultiMarathonLog, RaceMatch, RunnerRanking


class HtmlOutputTests(unittest.TestCase):
    def test_writes_combined_and_separate_pages_with_escaped_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_paths = (
                root / "top10_kanssajuoksijat.csv",
                root / "top10_kisat.csv",
                root / "monimaraton_sivut.csv",
            )
            report_path = root / "raportti.html"
            runner_name = '<script>alert("x")</script>'
            race_url = "https://juoksija.fi/race/?source=report&id=1"

            generated_paths = write_html_reports(
                [RunnerRanking(1, runner_name, 2)],
                [RaceMatch(race_url, "Race <Night>", 3)],
                [MultiMarathonLog("Event & More", race_url, 2, 4, "<multiple dates>")],
                csv_paths,
                report_path,
            )

            self.assertEqual(
                set(generated_paths),
                {
                    report_path,
                    root / "top10_kanssajuoksijat.html",
                    root / "top10_kisat.html",
                    root / "monimaraton_sivut.html",
                },
            )
            combined = report_path.read_text(encoding="utf-8")
            self.assertIn('lang="fi"', combined)
            self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", combined)
            self.assertNotIn("<script>", combined)
            self.assertIn("Race &lt;Night&gt;", combined)
            self.assertIn("Event &amp; More", combined)
            self.assertIn(
                'href="https://juoksija.fi/race/?source=report&amp;id=1"',
                combined,
            )
            runner_page = (root / "top10_kanssajuoksijat.html").read_text(
                encoding="utf-8"
            )
            race_page = (root / "top10_kisat.html").read_text(encoding="utf-8")
            multi_marathon_page = (root / "monimaraton_sivut.html").read_text(
                encoding="utf-8"
            )
            self.assertIn("&lt;script&gt;", runner_page)
            self.assertIn("Race &lt;Night&gt;", race_page)
            self.assertIn("Event &amp; More", multi_marathon_page)

    def test_does_not_make_untrusted_urls_clickable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_paths = (
                root / "runners.csv",
                root / "races.csv",
                root / "multi.csv",
            )
            report_path = root / "report.html"

            write_html_reports(
                [],
                [RaceMatch("javascript:alert(1)", "Untrusted", 1)],
                [],
                csv_paths,
                report_path,
            )

            document = report_path.read_text(encoding="utf-8")
            self.assertIn("javascript:alert(1)", document)
            self.assertNotIn("<a href=", document)

    def test_runner_ties_keep_their_shared_rank_in_html(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_paths = (
                root / "runners.csv",
                root / "races.csv",
                root / "multi.csv",
            )
            report_path = root / "report.html"

            write_html_reports(
                [
                    RunnerRanking(4, "Markku Lauste", 7),
                    RunnerRanking(4, "Pekka Rutanen", 7),
                    RunnerRanking(6, "Next Runner", 6),
                ],
                [],
                [],
                csv_paths,
                report_path,
            )

            document = report_path.read_text(encoding="utf-8")
            self.assertIn("<td>4</td><td>Markku Lauste</td><td>7</td>", document)
            self.assertIn("<td>4</td><td>Pekka Rutanen</td><td>7</td>", document)
            self.assertIn("<td>6</td><td>Next Runner</td><td>6</td>", document)

    def test_omits_empty_multi_marathon_page_but_shows_combined_empty_state(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_paths = (
                root / "top10_kanssajuoksijat.csv",
                root / "top10_kisat.csv",
                root / "monimaraton_sivut.csv",
            )
            report_path = root / "raportti.html"

            write_html_reports([], [], [], csv_paths, report_path)

            self.assertFalse((root / "monimaraton_sivut.html").exists())
            combined = report_path.read_text(encoding="utf-8")
            self.assertIn(
                "Mahdollisia monimaraton- tai moniosakisasivuja ei löytynyt.",
                combined,
            )


if __name__ == "__main__":
    unittest.main()
