from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_memory_search_like import ApiCase  # noqa: E402


class TestMemoryPagination(ApiCase):
    SLUG = "mempage"

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        # Auto-curation rejects short or near-duplicate text, so each fact is a distinct sentence.
        facts = [
            "Ali prefers Arabic for all replies in the evening",
            "The weekly planning meeting is on Sunday at nine",
            "Ali's phone is a Samsung Galaxy A30 with an old WebView",
            "Backups of the platform database run every week",
            "The owner wants everything on the free tier only",
            "Reports should lead with the finding and give numbers",
            "Tasks that touch money always need written approval",
        ]
        for i, text in enumerate(facts):
            r = cls.client.post("/api/v1/memory/items", json={"subject": f"subject {i}", "memory_type": "semantic", "content": text, "source": "t"}, headers=cls.headers)
            assert r.status_code == 201 and r.json()["data"]["status"] != "rejected", r.text

    def _page(self, **params):
        r = self.client.get("/api/v1/memory/search", params=params, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]

    def test_pages_cover_everything_once_in_order(self) -> None:
        full = self._page(limit=100)
        self.assertIsNone(full["next_cursor"])
        all_ids = [i["id"] for i in full["items"]]
        self.assertEqual(len(all_ids), 7)

        seen, cursor, pages = [], None, 0
        while True:
            params = {"limit": 3}
            if cursor:
                params["cursor"] = cursor
            d = self._page(**params)
            seen += [i["id"] for i in d["items"]]
            pages += 1
            cursor = d["next_cursor"]
            if not cursor:
                break
        self.assertEqual(pages, 3)
        self.assertEqual(seen, all_ids)  # same order, no repeats, no gaps

    def test_exact_multiple_has_no_extra_page(self) -> None:
        d = self._page(limit=7)
        self.assertEqual(len(d["items"]), 7)
        self.assertIsNone(d["next_cursor"])

    def test_bad_cursor_is_422(self) -> None:
        r = self.client.get("/api/v1/memory/search", params={"cursor": "abc"}, headers=self.headers)
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
