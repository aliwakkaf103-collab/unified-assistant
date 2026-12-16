"""Near-duplicate embedding scan in memory extraction must be bounded.

Found 2026-12-03: _extract_memory_candidates compared each extracted fact
against EVERY active/candidate memory embedding the tenant has — an
unbounded SELECT of embedding blobs on every extraction pass, growing with
tenant memory size. The scan is now capped (default 500, most recently
updated first, overridable via MEMORY_NEARDUPE_SCAN_LIMIT, clamped to
1..5000), matching the bound b6/memory-active-bound added to the curation
path's active-memory load.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

MAIN = Path(__file__).resolve().parents[2] / "apps/api/app/conversations_api.py"


class TestNearDupeScanCap(unittest.TestCase):
    def test_scan_has_limit(self):
        src = MAIN.read_text()
        m = re.search(
            r"SELECT embedding FROM memory_items\s+WHERE tenant_id = \? AND status IN \('active', 'candidate'\) AND embedding IS NOT NULL\s+ORDER BY updated_at DESC LIMIT \?",
            src,
        )
        self.assertIsNotNone(m, "near-duplicate embedding scan is not bounded")

    def test_limit_env_override_clamped(self):
        src = MAIN.read_text()
        self.assertIn('MEMORY_NEARDUPE_SCAN_LIMIT', src)
        self.assertIn('min(5000, int(os.getenv("MEMORY_NEARDUPE_SCAN_LIMIT", "500")))', src)


if __name__ == "__main__":
    unittest.main()
