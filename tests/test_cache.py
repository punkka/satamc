import datetime
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

from satamc_cache import (
    cache_entry_is_fresh,
    fetch_page,
    load_exceptions,
    load_json_dict,
    normalize_url,
    save_cache,
)


class FakeResponse:
    def __init__(self, status_code=200, text="page", headers=None):
        self.status_code = status_code
        self.text = text
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            error = requests.HTTPError(f"HTTP {self.status_code}")
            error.response = requests.Response()
            error.response.status_code = self.status_code
            error.response.headers.update(self.headers)
            raise error


class CacheTests(unittest.TestCase):
    def test_cache_expiration_and_legacy_entries(self):
        old_timestamp = (
            datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(days=31)
        ).isoformat()
        self.assertFalse(cache_entry_is_fresh({"haettu": old_timestamp}, 30))
        self.assertTrue(cache_entry_is_fresh({"haettu": old_timestamp}, 0))
        self.assertTrue(cache_entry_is_fresh({"html": "legacy"}, 30))
        self.assertFalse(cache_entry_is_fresh([], 30))

    def test_fetch_uses_fresh_cache_without_request(self):
        cache = {"https://juoksija.fi/race/": {"html": "cached"}}
        with patch("satamc_cache.requests.get") as get:
            result = fetch_page("https://juoksija.fi/race/", cache, delay=0)
        self.assertEqual(result, ("cached", True))
        get.assert_not_called()

    def test_fetch_retries_temporary_http_failure_and_caches_success(self):
        cache = {}
        with patch(
            "satamc_cache.requests.get",
            side_effect=[FakeResponse(503), FakeResponse(text="fresh")],
        ) as get:
            with patch("satamc_cache.time.sleep") as sleep:
                result = fetch_page("https://juoksija.fi/race/", cache, delay=0)
        self.assertEqual(result, ("fresh", False))
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(1.0)
        self.assertEqual(cache["https://juoksija.fi/race/"]["html"], "fresh")
        self.assertIn("haettu", cache["https://juoksija.fi/race/"])

    def test_fetch_does_not_retry_non_transient_http_error(self):
        with patch(
            "satamc_cache.requests.get", return_value=FakeResponse(404)
        ) as get:
            with self.assertRaises(requests.HTTPError):
                fetch_page("https://juoksija.fi/missing/", {}, delay=0)
        get.assert_called_once()

    def test_fetch_retries_timeouts_before_raising(self):
        with patch(
            "satamc_cache.requests.get",
            side_effect=requests.Timeout("timed out"),
        ) as get:
            with patch("satamc_cache.time.sleep") as sleep:
                with self.assertRaises(requests.Timeout):
                    fetch_page("https://juoksija.fi/race/", {}, delay=0)
        self.assertEqual(get.call_count, 3)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1.0, 2.0])

    def test_stale_cache_entry_is_refetched(self):
        old_timestamp = (
            datetime.datetime.now(datetime.timezone.utc)
            - datetime.timedelta(days=31)
        ).isoformat()
        cache = {
            "https://juoksija.fi/race/": {
                "html": "old",
                "haettu": old_timestamp,
            }
        }
        with patch(
            "satamc_cache.requests.get", return_value=FakeResponse(text="new")
        ):
            html, from_cache = fetch_page(
                "https://juoksija.fi/race/", cache, delay=0, max_age_days=30
            )
        self.assertEqual(html, "new")
        self.assertFalse(from_cache)
        self.assertEqual(cache["https://juoksija.fi/race/"]["html"], "new")

    def test_json_load_reports_invalid_content(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text("{invalid", encoding="utf-8")
            with patch("builtins.print") as output:
                self.assertEqual(load_json_dict(path), {})
            output.assert_called_once()

    def test_exception_modes_are_normalized_and_validated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "exceptions.json"
            path.write_text(
                json.dumps(
                    {
                        "https://www.juoksija.fi/race": {"tila": "pvm_klo"},
                        "https://juoksija.fi/unsupported/": {"tila": "unknown"},
                        "https://juoksija.fi/invalid/": "not an object",
                    }
                ),
                encoding="utf-8",
            )
            with patch("builtins.print") as output:
                exceptions = load_exceptions(path)
        self.assertEqual(
            exceptions,
            {"https://juoksija.fi/race/": {"tila": "pvm_klo"}},
        )
        self.assertEqual(output.call_count, 2)
        self.assertEqual(normalize_url("https://WWW.JUOKSIJA.FI//race"), "https://juoksija.fi/race/")

    def test_cache_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            content = {"https://juoksija.fi/race/": {"html": "ä"}}
            save_cache(path, content)
            self.assertEqual(load_json_dict(path), content)
            self.assertFalse(path.with_suffix(".tmp").exists())

    def test_failed_cache_replace_keeps_previous_file_and_cleans_temp(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            path.write_text('{"old": true}', encoding="utf-8")
            with patch.object(Path, "replace", side_effect=OSError("disk error")):
                with patch("builtins.print"):
                    save_cache(path, {"new": True})
            self.assertEqual(path.read_text(encoding="utf-8"), '{"old": true}')
            self.assertFalse(path.with_suffix(".tmp").exists())


if __name__ == "__main__":
    unittest.main()
