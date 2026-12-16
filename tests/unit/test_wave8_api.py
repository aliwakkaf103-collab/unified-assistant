"""Wave 8 API: P21 contacts CSV import, P23 document re-index, P24 citations, P28 onboarding status."""
from __future__ import annotations

import base64
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

F = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
F.close()
URL_ = f"sqlite:///{F.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

PW = "Strong-W8-Password-2026!"
A, B = "w8a@example.test", "w8b@example.test"
DOC = "Alpha paragraph about invoices and billing.\n\nSecond paragraph about hiring plans and budgets.\n\nThird paragraph about the office move."


class TestWave8Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN")}
        os.environ["DATABASE_URL"] = URL_
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(URL_)
        auth_rate_limiter.reset()
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.tok = {}
        for i, e in enumerate((A, B)):
            assert cls.c.post("/api/v1/auth/register", json={"email": e, "password": PW, "display_name": "T", "tenant_name": "T WS", "tenant_slug": f"w8-{i}"}).status_code == 201
            r = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": e, "password": PW})
            cls.tok[e] = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(F.name):
            os.remove(F.name)

    def req(self, who, method, path, **kw):
        return TestClient(app, raise_server_exceptions=False).request(method, "/api/v1" + path, headers=self.tok[who], **kw)

    def upload(self, who, text=DOC, name="w8.txt"):
        r = self.req(who, "POST", "/documents/upload", json={"filename": name, "mime_type": "text/plain", "content_base64": base64.b64encode(text.encode()).decode(), "chunk_size": 100, "chunk_overlap": 0})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["document_id"]

    # ---- P21
    def test_contacts_import_creates_skips_and_rejects(self) -> None:
        csv_text = "Name,Email,Phone\nAda,ada@x.test,123\nBob,,\n,nobody@x.test,1\nCy,not-an-email,1\nAda Dup,ADA@x.test,9\n=cmd(),eve@x.test,\n"
        r = self.req(A, "POST", "/contacts/import", json={"csv_text": csv_text})
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual((d["created"], d["skipped_duplicates"], d["rejected_count"], d["total_rows"]), (3, 1, 2, 6))
        self.assertEqual({x["reason"] for x in d["rejected"]}, {"blank_name", "invalid_email"})
        names = [c["name"] for c in self.req(A, "GET", "/contacts").json()["data"]["items"]]
        self.assertIn("Ada", names)
        self.assertIn("'=cmd()", names)  # formula neutralised
        # second import of the same file adds nothing new with an email
        d2 = self.req(A, "POST", "/contacts/import", json={"csv_text": csv_text}).json()["data"]
        self.assertEqual(d2["created"], 1)  # only the email-less Bob can repeat

    def test_contacts_import_is_per_user_and_dry_run_writes_nothing(self) -> None:
        r = self.req(B, "POST", "/contacts/import", json={"csv_text": "name,email\nZed,zed@x.test\n", "dry_run": True})
        self.assertEqual(r.json()["data"]["created"], 1)
        self.assertEqual(self.req(B, "GET", "/contacts").json()["data"]["items"], [])
        self.req(B, "POST", "/contacts/import", json={"csv_text": "name,email\nZed,zed@x.test\n"})
        self.assertNotIn("Zed", [c["name"] for c in self.req(A, "GET", "/contacts").json()["data"]["items"]])
        self.assertEqual(len(self.req(B, "GET", "/contacts").json()["data"]["items"]), 1)

    def test_contacts_import_bounds_and_header(self) -> None:
        self.assertEqual(self.req(A, "POST", "/contacts/import", json={"csv_text": "email\na@x.test\n"}).status_code, 400)
        self.assertEqual(self.req(A, "POST", "/contacts/import", json={"csv_text": "name\n"}).status_code, 400)
        many = "name\n" + "\n".join(f"P{i}" for i in range(201)) + "\n"
        self.assertEqual(self.req(A, "POST", "/contacts/import", json={"csv_text": many}).status_code, 413)
        self.assertEqual(self.req(A, "POST", "/contacts/import", json={"csv_text": "x" * 200001}).status_code, 422)
        self.assertEqual(TestClient(app, raise_server_exceptions=False).post("/api/v1/contacts/import", json={"csv_text": "name\nA\n"}).status_code, 401)

    def test_contacts_import_semicolon_and_bom(self) -> None:
        r = self.req(A, "POST", "/contacts/import", json={"csv_text": "\ufeffName;Email\nSemi;semi@x.test\n"})
        self.assertEqual(r.json()["data"]["created"], 1, r.text)

    # ---- P23
    def test_reindex_reembeds_and_audits(self) -> None:
        doc = self.upload(A)
        r = self.req(A, "POST", f"/documents/{doc}/reindex")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual((d["status"], d["progress_pct"], d["previous_status"]), ("indexed", 100, "indexed"))
        self.assertGreaterEqual(d["chunks_count"], 2)
        db = sqlite3.connect(F.name)
        n = db.execute("SELECT count(*) FROM audit_events WHERE action = 'document.reindexed' AND resource_id = ?", (doc,)).fetchone()[0]
        db.close()
        self.assertEqual(n, 1)

    def test_reindex_failure_keeps_status_and_other_tenant_is_404(self) -> None:
        doc = self.upload(A, name="w8b.txt")
        with mock.patch("app.documents_reindex.get_embedding_provider", side_effect=RuntimeError("boom secret-key-123")):
            r = self.req(A, "POST", f"/documents/{doc}/reindex")
        self.assertEqual(r.status_code, 502)
        self.assertNotIn("secret-key-123", r.text)
        self.assertEqual(self.req(A, "GET", f"/documents/{doc}").json()["data"]["status"], "indexed")
        self.assertEqual(self.req(B, "POST", f"/documents/{doc}/reindex").status_code, 404)
        self.assertEqual(self.req(A, "POST", "/documents/not-a-uuid/reindex").status_code, 400)

    def test_reindex_busy_and_no_chunks(self) -> None:
        doc = self.upload(A, name="w8c.txt")
        db = sqlite3.connect(F.name)
        db.execute("UPDATE documents SET status = 'processing', updated_at = ? WHERE id = ?", (__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(), doc))
        db.commit()
        self.assertEqual(self.req(A, "POST", f"/documents/{doc}/reindex").status_code, 409)
        # a stale 'processing' row (crashed run) can be re-indexed
        db.execute("UPDATE documents SET updated_at = '2020-01-01T00:00:00+00:00' WHERE id = ?", (doc,))
        db.commit()
        r = self.req(A, "POST", f"/documents/{doc}/reindex")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["previous_status"], "processing")
        db.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc,))
        db.commit()
        db.close()
        self.assertEqual(self.req(A, "POST", f"/documents/{doc}/reindex").status_code, 409)

    # ---- P24
    def test_citations_return_full_chunk_with_source(self) -> None:
        doc = self.upload(A, name="w8cite.txt")
        r = self.req(A, "GET", "/knowledge/citations", params={"query": "hiring plans budgets"})
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["data"]["items"]
        self.assertTrue(items)
        top = items[0]
        self.assertEqual(top["n"], 1)
        self.assertTrue(top["untrusted_content"])
        self.assertIn("hiring", top["text"])
        self.assertEqual(top["filename"], "w8cite.txt")
        self.assertIsNotNone(top["chunk_index"])
        self.assertTrue(all(i["document_id"] for i in items))
        one = self.req(A, "GET", "/knowledge/citations", params={"query": "hiring", "document_id": doc}).json()["data"]["items"]
        self.assertTrue(all(i["document_id"] == doc for i in one))

    def test_citations_are_tenant_scoped_and_validated(self) -> None:
        self.upload(A, text="Unique zebra marker sentence for tenant A only.", name="w8zebra.txt")
        got = self.req(B, "GET", "/knowledge/citations", params={"query": "zebra marker"}).json()["data"]["items"]
        self.assertEqual([i for i in got if "zebra" in i["text"]], [])
        self.assertEqual(self.req(A, "GET", "/knowledge/citations").status_code, 422)
        self.assertEqual(self.req(A, "GET", "/knowledge/citations", params={"query": "   "}).status_code, 400)
        self.assertEqual(self.req(A, "GET", "/knowledge/citations", params={"query": "x", "document_id": "nope"}).status_code, 400)

    # ---- P28
    def test_onboarding_steps_follow_real_activity(self) -> None:
        r = self.req(B, "GET", "/onboarding")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual([s["key"] for s in d["steps"]], ["chat", "memory", "document", "task"])
        self.assertEqual(d["total"], 4)
        before = d["done"]
        self.upload(B, name="w8onb.txt")
        d2 = self.req(B, "GET", "/onboarding").json()["data"]
        self.assertEqual(d2["done"], before + 1)
        self.assertTrue(next(s for s in d2["steps"] if s["key"] == "document")["done"])
        self.assertFalse(d2["complete"])
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/onboarding").status_code, 401)

    # ---- P16 (gallery already shipped with the skill foundry; this pins its contract)
    def test_skill_gallery_is_read_only_bilingual_and_hides_prompts(self) -> None:
        r = self.req(A, "GET", "/skill-templates")
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["data"]["items"]
        self.assertGreaterEqual(len(items), 5)
        for t in items:
            self.assertTrue(t["read_only"] and t["free_llm_only"], t["key"])
            for f in ("name_en", "name_ar", "description_en", "description_ar"):
                self.assertTrue(t[f].strip(), f"{t['key']}.{f}")
            self.assertNotIn("task", t)  # the internal prompt is never sent to the client
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get("/api/v1/skill-templates").status_code, 401)


if __name__ == "__main__":
    unittest.main()
