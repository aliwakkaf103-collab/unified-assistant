"""0037: additive-only shape and reversible downgrade, checked by recording the SQL the migration emits.

No Postgres server was available when this was written, so this does not execute the SQL; run
`alembic upgrade head` / `downgrade -1` against a scratch database for the real up/down proof."""
from __future__ import annotations

import importlib
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "migrations/versions"))


class TestMigration0037(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.m = importlib.import_module("0037_agent_registry_m7")

    def _sql(self, fn) -> str:
        with mock.patch.object(self.m, "op") as op:
            fn()
        return "\n".join(c.args[0] for c in op.execute.call_args_list)

    def test_chain(self) -> None:
        self.assertEqual(self.m.down_revision, "0036_contacts_rls")
        self.assertEqual(self.m.revision, "0037_agent_registry_m7")

    def test_upgrade_is_additive_only(self) -> None:
        up = self._sql(self.m.upgrade).upper()
        for bad in ("DROP TABLE", "ALTER TABLE AGENT_DEFINITIONS", "ALTER TABLE TASKS", "DROP COLUMN", "DELETE FROM"):
            self.assertNotIn(bad, up)
        for t in ("AGENT_EVALUATIONS", "AGENT_MESSAGES", "SUPERVISOR_FINDINGS"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {t}", up)
            self.assertIn(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY", up.replace("\n", " ").replace("  ", " "))

    def test_downgrade_drops_exactly_the_new_tables(self) -> None:
        down = self._sql(self.m.downgrade)
        self.assertEqual(sorted(l.strip() for l in down.splitlines()), sorted(f"DROP TABLE IF EXISTS {t};" for t in ("agent_evaluations", "agent_messages", "supervisor_findings")))

    def test_rls_is_tenant_scoped_with_check(self) -> None:
        up = self._sql(self.m.upgrade)
        self.assertEqual(up.count("CREATE POLICY tenant_isolation"), 3)
        self.assertEqual(up.count("WITH CHECK"), 3)


if __name__ == "__main__":
    unittest.main()
