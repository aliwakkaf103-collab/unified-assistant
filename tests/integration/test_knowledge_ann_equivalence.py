from __future__ import annotations

import os
import random
import sys
import unittest
from unittest.mock import patch
import uuid
from pathlib import Path

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")
ROOT = Path(__file__).resolve().parents[2]
for p in ("apps/api", "packages/providers"):
    sys.path.insert(0, str(ROOT / p))


def _vec(rng: random.Random) -> list[float]:
    return [rng.uniform(-1, 1) for _ in range(1536)]


def _lit(v: list[float]) -> str:
    return "[" + ",".join(repr(x) for x in v) + "]"


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live knowledge search test")
class TestKnowledgeAnnEquivalence(unittest.TestCase):
    def test_candidate_path_finds_same_top_results_as_full_scan(self) -> None:
        import psycopg

        from app.services import knowledge as k
        from providers.embeddings import EmbeddingResult

        rng = random.Random(7)
        tid, uid, did = (str(uuid.uuid4()) for _ in range(3))
        target = _vec(rng)
        with psycopg.connect(TEST_PG_URL) as raw:
            raw.execute("SET session_replication_role = replica")
            raw.execute(
                "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (%s, %s, 't', 'standard', 'active', now(), now())",
                (tid, "t" + tid[:8]),
            )
            raw.execute(
                "INSERT INTO documents (id, tenant_id, owner_id, filename, storage_key, mime_type, size_bytes, checksum, status, created_at, updated_at) "
                "VALUES (%s, %s, %s, 'f.txt', 'k', 'text/plain', 1, 'c', 'indexed', now(), now())",
                (did, tid, uid),
            )
            for i in range(60):
                emb = target if i == 5 else _vec(rng)
                text = "needle keyword here" if i == 11 else f"plain chunk {i}"
                raw.execute(
                    "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, content, embedding, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s::vector, now())",
                    (str(uuid.uuid4()), tid, did, i, text, _lit(emb)),
                )
            raw.commit()

        class Prov:
            model_name = "x"
            dimensions = 1536

            def embed_text(self, text: str) -> EmbeddingResult:
                return EmbeddingResult(target, "x", 1536)

        from app.db import db_session

        old = (k.FULL_SCAN_MAX_ROWS, k.ANN_CANDIDATES)
        # B7: restore the environment afterwards. This test used to leave the superuser DATABASE_URL and
        # POSTGRES_ENFORCE_APP_ROLE=false set for the rest of the process, so every later integration test
        # (test_postgres_new_sql, test_postgres_rls) ran as superuser and RLS appeared to leak.
        env_patch = patch.dict(os.environ, {"DATABASE_URL": TEST_PG_URL, "POSTGRES_ENFORCE_APP_ROLE": "false"})  # type: ignore[arg-type]
        env_patch.start()
        try:
            def run(full_max: int):
                k.FULL_SCAN_MAX_ROWS, k.ANN_CANDIDATES = full_max, 10
                with db_session(tenant_id=tid) as c:
                    return k.hybrid_knowledge_search(c, tenant_id=tid, query="needle", limit=5, embedding_provider=Prov())

            full = run(0)  # 0 disables the candidate path
            ann = run(10)  # 60 chunks > 10 rows, so candidates are used
            self.assertEqual([r["id"] for r in full[:2]], [r["id"] for r in ann[:2]])
            self.assertTrue(any("needle" in r["snippet"] for r in ann))
        finally:
            env_patch.stop()
            k.FULL_SCAN_MAX_ROWS, k.ANN_CANDIDATES = old
            with psycopg.connect(TEST_PG_URL) as raw:
                raw.execute("SET session_replication_role = replica")
                raw.execute("DELETE FROM document_chunks WHERE tenant_id = %s", (tid,))
                raw.execute("DELETE FROM documents WHERE tenant_id = %s", (tid,))
                raw.execute("DELETE FROM tenants WHERE id = %s", (tid,))
                raw.commit()


if __name__ == "__main__":
    unittest.main()
