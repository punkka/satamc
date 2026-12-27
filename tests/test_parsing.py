import unittest

from bs4 import BeautifulSoup

from satamc_models import MultiMarathonLog, RaceSection, Runner
from satamc_parsing import (
    evaluate_multi_marathon_page,
    extract_article_text,
    extract_title,
    extract_valid_dates,
    is_valid_date,
    matching_runner_names,
    name_is_in_text,
    select_sections,
    split_date_headed_sections,
    split_date_time_headed_sections,
    split_result_blocks,
)


class ParsingTests(unittest.TestCase):
    def test_validates_calendar_dates(self):
        self.assertTrue(is_valid_date(29, 2, 2024))
        self.assertFalse(is_valid_date(29, 2, 2023))
        self.assertFalse(is_valid_date(31, 4, 2024))
        self.assertFalse(is_valid_date(32, 1))

    def test_name_matching_handles_name_order_and_initials(self):
        self.assertTrue(name_is_in_text("petri s. juuti", "Petri S.", "Juuti"))
        self.assertTrue(name_is_in_text("juuti s petri", "Petri S.", "Juuti"))
        self.assertTrue(name_is_in_text("juuti petri", "Petri", "Juuti"))
        self.assertFalse(name_is_in_text("petrinen juuti", "Petri", "Juuti"))

    def test_matching_runners_counts_duplicate_names_once(self):
        runners = [
            Runner("Ada", "Runner"),
            Runner("Ada", "Runner"),
            Runner("Bo", "Runner"),
        ]
        self.assertEqual(
            matching_runner_names("ada runner bo runner", runners),
            ["Ada Runner", "Bo Runner"],
        )

    def test_splits_result_lists_when_rank_one_repeats(self):
        raw_text = "\n".join(
            [
                "Maraton miehet",
                "1. First Runner",
                "2. Runner",
                "3. Runner",
                "4. Runner",
                "5. Runner",
                "1. Second Runner",
                "2. Runner",
            ]
        )
        sections = split_result_blocks(raw_text)
        self.assertEqual(len(sections), 2)
        self.assertTrue(all(isinstance(section, RaceSection) for section in sections))

    def test_splits_date_and_date_time_headings(self):
        date_text = (
            "2.4.2026 Event 1\nRunners 1\n"
            "Su 3.4.2026 Event 2\nRunners 2"
        )
        date_sections = split_date_headed_sections(date_text)
        self.assertEqual(len(date_sections), 2)
        self.assertEqual(date_sections[0].name, "2.4.2026 Event 1")

        date_time_text = (
            "07.04.2026 klo 09:30 start A\nRunner 1\n"
            "08.04.2026 klo 10 start B\nRunner 2"
        )
        date_time_sections = split_date_time_headed_sections(date_time_text)
        self.assertEqual(len(date_time_sections), 2)

    def test_date_extraction_ignores_result_times_and_same_line_pairs(self):
        self.assertEqual(extract_valid_dates("2.4.2026 3.4.2026"), set())
        self.assertEqual(
            extract_valid_dates("2.4.2026 Event\n3.4.2026 Event\n01:02:03"),
            {"2.4.2026", "3.4.2026"},
        )

    def test_exception_override_and_default_sectioning(self):
        url = "https://juoksija.fi/tulokset-kisat/race/"
        exceptions = {url: {"tila": "paivamaaraotsikot"}}
        sections, mode, used_override = select_sections(
            url, "2.4.2026 Event\n1. Runner\n3.4.2026 Event\n2. Runner", exceptions
        )
        self.assertEqual(mode, "paivamaaraotsikot")
        self.assertTrue(used_override)
        self.assertEqual(len(sections), 2)
        self.assertFalse(select_sections(url, "1. Runner", {})[2])

    def test_extracts_article_text_and_title(self):
        soup = BeautifulSoup(
            "<article><h1> Race  title </h1><nav>Menu</nav>"
            "<form>Login</form><div class='entry-content'><p>Results</p></div></article>",
            "html.parser",
        )
        self.assertEqual(extract_title(soup, "fallback"), "Race title")
        text = extract_article_text(soup)
        self.assertIn("Results", text)
        self.assertNotIn("Menu", text)
        self.assertNotIn("Login", text)

    def test_detects_multi_marathon_page_only_with_strong_evidence(self):
        raw_text = "2.4.2026\n3.4.2026\nEtappi 1 maraton\n1. Runner"
        result = evaluate_multi_marathon_page(
            "url", "Event", raw_text, [RaceSection("Day", raw_text)]
        )
        self.assertIsInstance(result, MultiMarathonLog)
        self.assertIsNone(
            evaluate_multi_marathon_page(
                "url", "Ordinary", "1. Runner\n2. Runner", [RaceSection("race", "")]
            )
        )


if __name__ == "__main__":
    unittest.main()
