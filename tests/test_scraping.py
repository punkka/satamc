import unittest
from unittest.mock import patch

from satamc_scraping import (
    collect_race_links,
    get_archive_page_count,
    is_individual_race_url,
)


class ScrapingTests(unittest.TestCase):
    def test_filters_archive_and_external_urls(self):
        self.assertTrue(
            is_individual_race_url("https://juoksija.fi/tulokset-kisat/race/")
        )
        self.assertFalse(
            is_individual_race_url("https://juoksija.fi/tulokset-kisat/page/2/")
        )
        self.assertFalse(
            is_individual_race_url("https://example.com/tulokset-kisat/race/")
        )

    def test_collects_unique_normalized_race_links(self):
        html = """
        <a href="https://juoksija.fi/tulokset-kisat/race/?ref=x#results">Race</a>
        <a href="https://juoksija.fi/tulokset-kisat/race/">Duplicate</a>
        <a href="https://juoksija.fi/tulokset-kisat/page/2/">Archive</a>
        <a href="https://example.com/tulokset-kisat/foreign/">External</a>
        """
        with patch("satamc_scraping.fetch_page", return_value=(html, True)):
            links = collect_race_links(1, {}, False)
        self.assertEqual(links, ["https://juoksija.fi/tulokset-kisat/race/"])

    def test_reads_max_archive_page_from_pagination(self):
        html = """
        <nav class="pagination">
          <a href="https://juoksija.fi/tulokset-kisat/page/2/">2</a>
          <a href="https://juoksija.fi/tulokset-kisat/page/9/">9</a>
        </nav>
        """
        with patch("satamc_scraping.fetch_page", return_value=(html, False)) as fetch:
            page_count, fetched_freshly = get_archive_page_count({})
        self.assertEqual(page_count, 9)
        self.assertTrue(fetched_freshly)
        self.assertFalse(fetch.call_args.kwargs["force_refresh"])


if __name__ == "__main__":
    unittest.main()
