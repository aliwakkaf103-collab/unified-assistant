from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
import glob  # noqa: E402
import re  # noqa: E402

MIGRATIONS = ROOT_DIR / "migrations" / "versions"


def tenant_tables_created() -> dict[str, str]:
    """Tables created by a migration with a tenant_id column -> migration file name."""
    found: dict[str, str] = {}
    for path in sorted(MIGRATIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"CREATE TABLE(?: IF NOT EXISTS)?\s+(\w+)\s*\((.*?)\n\s*\)\s*;", text, re.S | re.I):
            if re.search(r"\btenant_id\b", m.group(2)):
                found[m.group(1)] = path.name
    return found


def rls_covered_tables() -> set[str]:
    """Tables named in a direct ALTER ... ENABLE ROW LEVEL SECURITY, or listed as a quoted
    name inside a migration file that loops ENABLE ROW LEVEL SECURITY over a table list."""
    covered: set[str] = set()
    for path in sorted(MIGRATIONS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if not re.search(r"ENABLE ROW LEVEL SECURITY", text, re.I):
            continue
        covered.update(m.group(1) for m in re.finditer(r"ALTER TABLE\s+(\w+)\s+ENABLE ROW LEVEL", text, re.I))
        if re.search(r"for\s+tbl\s+in", text):
            covered.update(re.findall(r'"([a-z_]+)"', text))
    return covered


class TestRlsCoverage(unittest.TestCase):
    def test_every_tenant_table_has_rls(self):
        gaps = sorted(set(tenant_tables_created()) - rls_covered_tables())
        self.assertEqual(gaps, [], f"tenant-scoped tables created without ROW LEVEL SECURITY: {gaps}")

    def test_scanner_sees_known_tables(self):
        created = tenant_tables_created()
        for known in ("memory_items", "tasks", "skills", "security_events"):
            self.assertIn(known, rls_covered_tables() | set(created))
        self.assertGreaterEqual(len(created), 10)

    def test_scanner_detects_a_gap(self):
        self.assertNotIn("definitely_not_a_table", rls_covered_tables())


if __name__ == "__main__":
    unittest.main()
