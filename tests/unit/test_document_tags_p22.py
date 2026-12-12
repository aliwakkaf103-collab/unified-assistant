"""P22: document tags + tag/filename filter; tenant isolation (404 on another tenant's document)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-P22-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


def _doc(name: str) -> dict:
    return {"filename": name, "storage_key": f"k/{uuid4()}", "mime_type": "text/plain", "size_bytes": 10, "checksum": "a" * 64}


class TestDocumentTags(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "p22a")
        cls.b = _register(cls.client, "p22b")

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _mk(self, headers, name) -> str:
        r = self.client.post("/api/v1/documents", json=_doc(name), headers=headers)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _search(self, headers, **params):
        r = self.client.get("/api/v1/document-search", params=params, headers=headers)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]["items"]

    def test_auth_required(self) -> None:
        self.assertEqual(self.client.get("/api/v1/document-search").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/document-tags").status_code, 401)
        self.assertEqual(self.client.put(f"/api/v1/documents/{uuid4()}/tags", json={"tags": []}).status_code, 401)

    def test_tag_filter_search_and_counts(self) -> None:
        d1 = self._mk(self.a, "invoice-march.txt")
        d2 = self._mk(self.a, "contract.txt")
        d3 = self._mk(self.a, "notes.txt")
        r = self.client.put(f"/api/v1/documents/{d1}/tags", json={"tags": ["Finance", "2026", "finance"]}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["tags"], ["2026", "finance"])
        self.client.put(f"/api/v1/documents/{d2}/tags", json={"tags": ["legal", "finance"]}, headers=self.a)
        self.assertEqual({i["filename"] for i in self._search(self.a, tag="FINANCE")}, {"invoice-march.txt", "contract.txt"})
        self.assertEqual([i["filename"] for i in self._search(self.a, tag="legal")], ["contract.txt"])
        self.assertEqual(self._search(self.a, tag="none"), [])
        self.assertEqual([i["filename"] for i in self._search(self.a, q="INVOICE")], ["invoice-march.txt"])
        self.assertEqual([i["filename"] for i in self._search(self.a, q="leg")], ["contract.txt"])  # tag text
        self.assertEqual([i["filename"] for i in self._search(self.a, q="contract", tag="finance")], ["contract.txt"])
        self.assertEqual(self._search(self.a, q="notes", tag="finance"), [])
        self.assertEqual(self._search(self.a, q="%"), [])
        by = {i["id"]: i["tags"] for i in self._search(self.a)}
        self.assertEqual(by[d1], ["2026", "finance"])
        self.assertEqual(by[d3], [])
        counts = {t["tag"]: t["count"] for t in self.client.get("/api/v1/document-tags", headers=self.a).json()["data"]["items"]}
        self.assertEqual((counts["finance"], counts["legal"], counts["2026"]), (2, 1, 1))
        # replace / clear
        self.client.put(f"/api/v1/documents/{d2}/tags", json={"tags": []}, headers=self.a)
        self.assertEqual([i["filename"] for i in self._search(self.a, tag="finance")], ["invoice-march.txt"])

    def test_validation(self) -> None:
        d = self._mk(self.a, "v.txt")
        for bad in (["a,b"], [" "], ["x" * 40], [str(i) for i in range(11)]):
            r = self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": bad}, headers=self.a)
            self.assertEqual(r.status_code, 400, (bad, r.text))
        self.assertEqual(self.client.put(f"/api/v1/documents/{d}/tags", json={}, headers=self.a).status_code, 422)
        self.assertEqual(self.client.put("/api/v1/documents/not-a-uuid/tags", json={"tags": []}, headers=self.a).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/document-search", params={"limit": 101}, headers=self.a).status_code, 422)

    def test_tenant_isolation(self) -> None:
        d = self._mk(self.a, "secret-plan.txt")
        self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": ["confidential"]}, headers=self.a)
        self.assertEqual(self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": ["x"]}, headers=self.b).status_code, 404)
        self.assertEqual(self._search(self.b, tag="confidential"), [])
        self.assertEqual(self._search(self.b, q="secret"), [])
        self.assertNotIn("confidential", [t["tag"] for t in self.client.get("/api/v1/document-tags", headers=self.b).json()["data"]["items"]])
        self.assertEqual(self.client.put(f"/api/v1/documents/{uuid4()}/tags", json={"tags": []}, headers=self.a).status_code, 404)
        self.assertEqual([i["tags"] for i in self._search(self.a, q="secret-plan")], [["confidential"]])

    def test_deleted_documents_are_hidden_and_not_taggable(self) -> None:
        d = self._mk(self.a, "gone.txt")
        self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": ["ghost"]}, headers=self.a)
        tid = self.client.get("/api/v1/me", headers=self.a).json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tid) as conn:
            conn.execute("UPDATE documents SET status = 'deleted' WHERE id = ?", (d,))
        self.assertEqual(self._search(self.a, tag="ghost"), [])
        self.assertNotIn("ghost", [t["tag"] for t in self.client.get("/api/v1/document-tags", headers=self.a).json()["data"]["items"]])
        self.assertEqual(self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": ["x"]}, headers=self.a).status_code, 404)

    def test_audit_actor_type_and_existing_routes(self) -> None:
        d = self._mk(self.a, "audit.txt")
        self.client.put(f"/api/v1/documents/{d}/tags", json={"tags": ["t1"]}, headers=self.a)
        tid = self.client.get("/api/v1/me", headers=self.a).json()["data"]["active_tenant_id"]
        with db_session(tenant_id=tid) as conn:
            row = conn.execute("SELECT actor_type FROM audit_events WHERE tenant_id = ? AND action = 'document.tags.update' ORDER BY occurred_at DESC LIMIT 1", (tid,)).fetchone()
        self.assertEqual(row["actor_type"], "user")
        self.assertEqual(self.client.get(f"/api/v1/documents/{d}", headers=self.a).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/documents", headers=self.a).status_code, 200)


if __name__ == "__main__":
    unittest.main()
