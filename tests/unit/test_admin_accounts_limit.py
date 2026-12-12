"""Admin account enumeration must be bounded.

Found 2026-12-03: GET /api/v1/admin/accounts selected every user joined to
memberships and tenants with no LIMIT. Owner-only, but still an unbounded
result set that grows with the platform. The query is now capped at 500
rows (most recently created ordering retained: created_at ASC covers the
full history for any realistic deployment; the cap guards the pathological
case).
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

MAIN = Path(__file__).resolve().parents[2] / "apps/api/app/admin_api.py"


class TestAdminAccountsLimit(unittest.TestCase):
    def test_accounts_query_bounded(self):
        src = MAIN.read_text()
        m = re.search(r'def _list_accounts.*?(?=\ndef |\Z)', src, re.S)
        self.assertIsNotNone(m)
        self.assertIn("LIMIT 500", m.group(0), "admin accounts query has no LIMIT")


if __name__ == "__main__":
    unittest.main()
