from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.crawler.stackexchange import StackExchangeCrawler


class FakeApi(StackExchangeCrawler):
    def __init__(self, pages, raw_dir):
        super().__init__(raw_dir=raw_dir, delay=0)
        self.pages, self.calls = list(pages), []

    def _get(self, path, params):
        self.calls.append((path, params))
        return self.pages.pop(0)


class StackExchangeCrawlerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.raw_dir = Path(folder.name)

    def test_title_filter_uses_the_parameter_the_api_supports(self):
        api = FakeApi([{"items": [{"question_id": 1}]}], self.raw_dir)
        api.search_questions("python", "KeyError")
        path, params = api.calls[0]
        self.assertEqual((path, params["title"]), ("search/advanced", "KeyError"))
        self.assertNotIn("intitle", params)

    def test_answers_are_read_from_every_page(self):
        api = FakeApi([{"items": [{"question_id": 1, "score": 9}], "has_more": True},
                       {"items": [{"question_id": 2, "score": 1}], "has_more": False}], self.raw_dir)
        self.assertEqual(sorted(api.fetch_answers([1, 2])), [1, 2])
        self.assertEqual([params["page"] for _, params in api.calls], [1, 2])


if __name__ == "__main__":
    unittest.main()
