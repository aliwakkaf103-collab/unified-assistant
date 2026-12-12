"""S24: deleting a document cascades to chunks/embeddings and tags - no orphans."""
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

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import db_session, init_db, utc_now  # noqa: E402
from app.document_cascade import orphan_counts  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402
from uuid import uuid4  # noqa: E402


class TestDocumentDeleteCascade(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "s24doc")
        cls.sess = login(app, "s24doc@example.test")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _make_doc_with_derivatives(self) -> tuple[str, str]:
        r = self.client.post(
            "/api/v1/documents",
            headers=self.sess["h"],
            json={"filename": "cascade.txt", "storage_key": f"k/s24-{uuid4().hex}", "mime_type": "text/plain", "size_bytes": 5, "checksum": f"s24-{uuid4().hex}"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        did = r.json()["data"]["id"]
        me = self.client.get("/api/v1/me", headers=self.sess["h"]).json()["data"]
        tid = me["active_tenant_id"]
        with db_session() as conn:
            conn.set_user_context(me["user"]["id"])
            conn.set_tenant_context(tid)
            now = utc_now()
            # PG-safe fixtures: chunk ids are real UUIDs (the column is uuid) and the
            # embedding matches vector(1536); SQLite accepted the old short forms.
            embedding = "[" + ",".join(["0.1"] * 1536) + "]"
            for i in range(3):
                conn.execute(
                    "INSERT INTO document_chunks (id, tenant_id, document_id, chunk_index, content, embedding, embedding_model, embedding_dim, metadata, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, '{}', ?)",
                    (str(uuid4()), tid, did, i, f"chunk {i}", embedding, "test-model", 1536, now),
                )
            conn.execute(
                "INSERT INTO document_tags (document_id, tenant_id, tag, created_at) VALUES (?, ?, ?, ?)",
                (did, tid, "s24tag", now),
            )
        return did, tid

    def test_delete_removes_chunks_embeddings_and_tags(self) -> None:
        did, tid = self._make_doc_with_derivatives()
        r = self.client.request("DELETE", f"/api/v1/documents/{did}", headers=self.sess["h"])
        self.assertEqual(r.status_code, 200, r.text)
        with db_session() as conn:
            conn.set_tenant_context(tid)
            chunks = conn.execute("SELECT COUNT(*) AS n FROM document_chunks WHERE document_id = ?", (did,)).fetchone()["n"]
            tags = conn.execute("SELECT COUNT(*) AS n FROM document_tags WHERE document_id = ?", (did,)).fetchone()["n"]
            status = conn.execute("SELECT status FROM documents WHERE id = ?", (did,)).fetchone()["status"]
            audit = conn.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE action = 'document.deleted' AND resource_id = ?", (did,)
            ).fetchone()["n"]
        self.assertEqual(int(chunks), 0, "chunks (and their embeddings) must be gone")
        self.assertEqual(int(tags), 0, "tags must be gone")
        self.assertEqual(status, "deleted")
        self.assertGreaterEqual(int(audit), 1)

    def test_orphan_counts_zero_after_delete(self) -> None:
        did, tid = self._make_doc_with_derivatives()
        self.client.request("DELETE", f"/api/v1/documents/{did}", headers=self.sess["h"])
        with db_session() as conn:
            conn.set_tenant_context(tid)
            self.assertEqual(orphan_counts(conn, tid), {"orphan_chunks": 0, "orphan_tags": 0})
            self.assertEqual(orphan_counts(conn, tid, did), {"orphan_chunks": 0, "orphan_tags": 0})

    def test_orphan_counts_detects_a_fabricated_orphan(self) -> None:
        did, tid = self._make_doc_with_derivatives()
        # Simulate a broken delete: the document is soft-deleted but its
        # chunks and tags survive (a hard documents delete would trip the FK).
        with db_session() as conn:
            conn.set_tenant_context(tid)
            conn.execute("UPDATE documents SET status = 'deleted' WHERE id = ?", (did,))
        with db_session() as conn:
            conn.set_tenant_context(tid)
            counts = orphan_counts(conn, tid, did)
        self.assertEqual(counts["orphan_chunks"], 3)
        self.assertEqual(counts["orphan_tags"], 1)
        # Leave no fabricated orphans behind for the other tests in this tenant.
        with db_session() as conn:
            conn.set_tenant_context(tid)
            conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (did,))
            conn.execute("DELETE FROM document_tags WHERE document_id = ?", (did,))


if __name__ == "__main__":
    unittest.main()
