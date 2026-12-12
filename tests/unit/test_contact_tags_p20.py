"""P20: contact tags + tag/text search; per-user isolation (404 on another user's contact)."""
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
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.tag_utils import normalize_tags  # noqa: E402
from app.deps import ApiError  # noqa: E402

_PW = "Strong-P20-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"})
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class TestNormalize(unittest.TestCase):
    def test_normalize_and_limits(self) -> None:
        self.assertEqual(normalize_tags(["  VIP ", "vip", "Team  Lead", "عميل"]), ["vip", "team lead", "عميل"])
        for bad in ([" "], ["a" * 33], ["a,b"], ["50%"], ["a_b"], [str(i) for i in range(11)]):
            with self.assertRaises(ApiError):
                normalize_tags(bad)


class TestContactTags(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.a = _register(cls.client, "p20a")
        cls.b = _register(cls.client, "p20b")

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

    def _mk(self, headers, name, **kw) -> str:
        r = self.client.post("/api/v1/contacts", json={"name": name, **kw}, headers=headers)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _search(self, headers, **params):
        r = self.client.get("/api/v1/contacts/search", params=params, headers=headers)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]["items"]

    def test_auth_required(self) -> None:
        self.assertEqual(self.client.get("/api/v1/contacts/search").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/contacts/tags").status_code, 401)
        self.assertEqual(self.client.put(f"/api/v1/contacts/{uuid4()}/tags", json={"tags": []}).status_code, 401)

    def test_tag_set_filter_search_and_listing(self) -> None:
        c1 = self._mk(self.a, "Layla Hassan", email="layla@example.test", notes="supplier of dates")
        c2 = self._mk(self.a, "Omar Zayed", phone="+963 11 5550100")
        c3 = self._mk(self.a, "Sara Nouri")
        r = self.client.put(f"/api/v1/contacts/{c1}/tags", json={"tags": ["VIP", " Family ", "vip"]}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["tags"], ["family", "vip"])
        self.client.put(f"/api/v1/contacts/{c2}/tags", json={"tags": ["vip", "work"]}, headers=self.a)
        # tag filter (case-insensitive input)
        names = [i["name"] for i in self._search(self.a, tag="VIP")]
        self.assertEqual(names, ["Layla Hassan", "Omar Zayed"])
        self.assertEqual([i["name"] for i in self._search(self.a, tag="work")], ["Omar Zayed"])
        self.assertEqual(self._search(self.a, tag="nothing"), [])
        # text search: name, email, phone, notes, tag text
        self.assertEqual([i["name"] for i in self._search(self.a, q="layla")], ["Layla Hassan"])
        self.assertEqual([i["name"] for i in self._search(self.a, q="5550100")], ["Omar Zayed"])
        self.assertEqual([i["name"] for i in self._search(self.a, q="dates")], ["Layla Hassan"])
        self.assertEqual([i["name"] for i in self._search(self.a, q="fam")], ["Layla Hassan"])
        # q + tag combine with AND
        self.assertEqual([i["name"] for i in self._search(self.a, q="omar", tag="vip")], ["Omar Zayed"])
        self.assertEqual(self._search(self.a, q="sara", tag="vip"), [])
        # wildcard characters are literal
        self.assertEqual(self._search(self.a, q="%"), [])
        self.assertEqual(self._search(self.a, q="_"), [])
        # tags are returned on each item; untagged contact has []
        by = {i["id"]: i["tags"] for i in self._search(self.a)}
        self.assertEqual(by[c1], ["family", "vip"])
        self.assertEqual(by[c3], [])
        # tag list with counts
        tl = self.client.get("/api/v1/contacts/tags", headers=self.a).json()["data"]["items"]
        counts = {t["tag"]: t["count"] for t in tl}
        self.assertEqual((counts["vip"], counts["family"], counts["work"]), (2, 1, 1))
        # replacing clears removed tags; empty list clears all
        self.client.put(f"/api/v1/contacts/{c1}/tags", json={"tags": []}, headers=self.a)
        self.assertEqual([i["name"] for i in self._search(self.a, tag="vip")], ["Omar Zayed"])

    def test_validation(self) -> None:
        c = self._mk(self.a, "Validation Person")
        for bad in (["a,b"], [" "], ["x" * 40], [str(i) for i in range(11)]):
            r = self.client.put(f"/api/v1/contacts/{c}/tags", json={"tags": bad}, headers=self.a)
            self.assertEqual(r.status_code, 400, (bad, r.text))
            self.assertEqual(r.json()["error"]["code"], "VALIDATION_ERROR")
        self.assertEqual(self.client.put(f"/api/v1/contacts/{c}/tags", json={}, headers=self.a).status_code, 422)
        self.assertEqual(self.client.put(f"/api/v1/contacts/not-a-uuid/tags", json={"tags": []}, headers=self.a).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/contacts/search", params={"tag": "x" * 40}, headers=self.a).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/contacts/search", params={"limit": 0}, headers=self.a).status_code, 422)

    def test_isolation_between_users(self) -> None:
        c = self._mk(self.a, "Private Pal")
        self.client.put(f"/api/v1/contacts/{c}/tags", json={"tags": ["secret"]}, headers=self.a)
        # user B: cannot tag it (404), cannot see it by tag/text, tag list is empty of it
        r = self.client.put(f"/api/v1/contacts/{c}/tags", json={"tags": ["hijack"]}, headers=self.b)
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self._search(self.b, tag="secret"), [])
        self.assertEqual(self._search(self.b, q="Private"), [])
        self.assertNotIn("secret", [t["tag"] for t in self.client.get("/api/v1/contacts/tags", headers=self.b).json()["data"]["items"]])
        self.assertEqual(self.client.put(f"/api/v1/contacts/{uuid4()}/tags", json={"tags": []}, headers=self.a).status_code, 404)
        # A's tags are untouched
        self.assertEqual([i["tags"] for i in self._search(self.a, q="Private Pal")], [["secret"]])

    def test_existing_contact_routes_unchanged(self) -> None:
        r = self.client.get("/api/v1/contacts", headers=self.a)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/contacts", params={"q": "layla"}, headers=self.a).status_code, 200)


if __name__ == "__main__":
    unittest.main()
