from __future__ import annotations

import os
import unittest

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live index test")
class TestPerfIndexes(unittest.TestCase):
    def test_indexes_present_and_duplicates_gone(self) -> None:
        import psycopg

        with psycopg.connect(TEST_PG_URL) as conn:
            names = {r[0] for r in conn.execute("SELECT indexname FROM pg_indexes WHERE schemaname = 'public'").fetchall()}
            dups = conn.execute(
                "SELECT count(*) FROM (SELECT 1 FROM pg_index GROUP BY indrelid, indkey, indclass, indpred::text, indexprs::text "
                "HAVING count(*) > 1) d"
            ).fetchone()[0]
        for n in ("idx_audit_tenant_resource", "idx_memory_active_updated", "idx_memory_live_rank"):
            self.assertIn(n, names)
        for n in ("idx_messages_tenant_conv_seq", "idx_idempotency_tenant_key"):
            self.assertNotIn(n, names)
        self.assertEqual(dups, 0)


if __name__ == "__main__":
    unittest.main()
