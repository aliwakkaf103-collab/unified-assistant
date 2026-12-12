from __future__ import annotations

import os
import unittest

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live pgvector hybrid search test")
class TestPgvectorHybridSearchP3(unittest.TestCase):
    def test_pgvector_hnsw_and_tsv_indexes_exist(self) -> None:
        import psycopg

        with psycopg.connect(TEST_PG_URL) as conn:
            rows = conn.execute(
                "SELECT indexname FROM pg_indexes WHERE tablename IN ('document_chunks', 'memory_items')"
            ).fetchall()
            names = {r[0] for r in rows}
            self.assertIn("idx_doc_chunks_hnsw", names)
            self.assertIn("idx_doc_chunks_tsv", names)
            self.assertIn("idx_memory_items_hnsw", names)


if __name__ == "__main__":
    unittest.main()
