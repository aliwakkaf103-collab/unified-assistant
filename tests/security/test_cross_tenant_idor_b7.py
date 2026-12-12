"""B7: cross-tenant IDOR sweep. Tenant A owns real resources; user B (another tenant) calls EVERY route
that has an id path parameter using A's ids, with a schema-generated body, and must never get a 2xx or a 5xx,
never see A's marker text, and must leave A's data intact. Body-borne ids (project_id) are probed separately."""
from __future__ import annotations

import base64
import os
import re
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
_ENV = ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN")

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter, login_email_limiter  # noqa: E402

MARK = "ZEBRA-TENANT-A-MARKER"
PNG = base64.b64encode(
    base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
).decode()
PW_A = "Strong-Orchid-Alpha-2026!"
PW_B = "Strong-Orchid-Bravo-2026!"
# Param names that are not tenant-owned resources (admin-only, sessions of the caller, preset names...).
PARAM_SEED = {"project_id": "project", "conversation_id": "conversation", "contact_id": "contact", "task_id": "task",
              "parent_id": "task", "item_id": "memory", "skill_id": "skill", "document_id": "document",
              "device_id": "device", "integration_id": "integration", "template_id": "template", "attachment_id": "attachment"}


# Tenant-scoped list queries: another tenant's id simply matches nothing, so they answer 200 with an empty list.
EMPTY_LIST_OK = {("GET", "/api/v1/skills/{skill_id}/runs")}


def _sample(schema: dict, comps: dict, depth=0):
    if "$ref" in schema:
        return _sample(comps[schema["$ref"].split("/")[-1]], comps, depth)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            opts = [o for o in schema[key] if o.get("type") != "null"]
            return _sample(opts[0], comps, depth) if opts else None
    t = schema.get("type")
    if t == "object" or "properties" in schema:
        if depth > 3:
            return {}
        req = schema.get("required", [])
        return {k: _sample(v, comps, depth + 1) for k, v in schema.get("properties", {}).items() if k in req}
    if t == "array":
        return []
    if t == "integer":
        return max(1, int(schema.get("minimum", 1)))
    if t == "number":
        return 1.0
    if t == "boolean":
        return True
    fmt = schema.get("format")
    if fmt == "uuid":
        return str(uuid4())
    if fmt == "email":
        return "x@example.test"
    return "x" * max(1, int(schema.get("minLength", 1)))


class TestCrossTenantIdor(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(_DB_URL)
        cls._reset()
        cls.a = cls._user("tenant-a@example.test", PW_A, "Alpha WS", "alpha-ws")
        cls.b = cls._user("tenant-b@example.test", PW_B, "Bravo WS", "bravo-ws")
        cls.ids: dict[str, str] = {}
        cls._seed()

    @classmethod
    def _reset(cls):
        for lim in (api_rate_limiter, auth_rate_limiter, login_email_limiter):
            lim.reset()

    @classmethod
    def _user(cls, email, pw, tenant, slug):
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/api/v1/auth/register", json={"email": email, "password": pw, "display_name": slug, "tenant_name": tenant, "tenant_slug": slug})
        assert r.status_code == 201, r.text
        r = c.post("/api/v1/auth/session", json={"email": email, "password": pw})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

    @classmethod
    def _post(cls, path, body, expect=(200, 201, 202)):
        cls._reset()
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.post(path, json=body, headers=cls.a)
        return r.json().get("data") if r.status_code in expect else None

    @classmethod
    def _seed(cls):
        proj = cls._post("/api/v1/projects", {"key": "ALPHA", "name": MARK})
        pid = proj["id"] if proj else None
        cls.ids["project"] = pid
        if pid:
            d = cls._post("/api/v1/conversations", {"project_id": pid, "title": MARK})
            cls.ids["conversation"] = (d or {}).get("id")
            d = cls._post("/api/v1/tasks", {"project_id": pid, "title": MARK})
            cls.ids["task"] = (d or {}).get("id")
        d = cls._post("/api/v1/contacts", {"name": MARK})
        cls.ids["contact"] = (d or {}).get("id")
        d = cls._post("/api/v1/memory/items", {"subject": MARK, "memory_type": "semantic", "content": MARK + " private fact", "source": "chat"})
        cls.ids["memory"] = (d or {}).get("id")
        d = cls._post("/api/v1/skills", {"name": MARK, "checksum": "a" * 64})
        cls.ids["skill"] = (d or {}).get("id")
        d = cls._post("/api/v1/documents/upload", {"filename": "a.txt", "mime_type": "text/plain", "content_base64": base64.b64encode((MARK + " body").encode()).decode()})
        cls.ids["document"] = (d or {}).get("id") or (d or {}).get("document_id")
        d = cls._post("/api/v1/devices/enroll", {"platform": "android", "device_name": MARK})
        cls.ids["device"] = (d or {}).get("id") or (d or {}).get("device_id")
        d = cls._post("/api/v1/task-templates", {"name": MARK, "title": MARK})
        cls.ids["template"] = (d or {}).get("id")
        d = cls._post("/api/v1/chat/attachments", {"filename": "a.png", "mime_type": "image/png", "data_base64": PNG})
        cls.ids["attachment"] = (d or {}).get("attachment_id") or (d or {}).get("id")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_seed_created_core_resources(self):
        # Guard against a vacuous sweep: the sweep is only meaningful if A really owns these.
        for key in ("project", "conversation", "task", "contact", "memory", "skill", "document", "device", "template"):
            self.assertTrue(self.ids.get(key), f"seed failed for {key}: {self.ids}")

    def test_b_cannot_touch_a_resources_by_path_id(self):
        schema = app.openapi()
        comps = schema.get("components", {}).get("schemas", {})
        leaks, bad_status = [], []
        checked = 0
        for route in app.routes:
            methods = getattr(route, "methods", None)
            if not methods or "{" not in route.path:
                continue
            if route.path.startswith(("/api/v1/admin/", "/api/v1/tenants/")) or route.path == "/api/v1/auth/sessions/{session_id}":
                continue  # owner/admin-only or caller-own sessions: covered by the admin authz matrix
            for method in sorted(methods - {"HEAD", "OPTIONS"}):
                path = re.sub(r"\{(\w+)\}", lambda m: str(self.ids.get(PARAM_SEED.get(m.group(1), "")) or uuid4()), route.path)
                body = None
                if method != "GET":
                    rb = schema["paths"].get(route.path, {}).get(method.lower(), {}).get("requestBody", {})
                    js = rb.get("content", {}).get("application/json", {}).get("schema")
                    body = _sample(js, comps) if js else {}
                self._reset()
                with TestClient(app, raise_server_exceptions=False) as c:
                    r = c.request(method, path, json=body, headers=self.b)
                checked += 1
                if r.status_code >= 500 or (r.status_code < 400 and (method, route.path) not in EMPTY_LIST_OK):
                    bad_status.append((r.status_code, method, route.path))
                if (method, route.path) in EMPTY_LIST_OK and r.status_code == 200:
                    self.assertEqual(r.json()["data"]["items"], [], route.path)
                if MARK in r.text:
                    leaks.append((method, route.path))
        self.assertGreater(checked, 60)
        self.assertEqual(leaks, [], "tenant A data visible to tenant B")
        self.assertEqual(bad_status, [], "tenant B got a success or a crash on tenant A ids")

    def test_a_data_intact_after_b_attacks(self):
        self.test_b_cannot_touch_a_resources_by_path_id()
        self._reset()
        with TestClient(app, raise_server_exceptions=False) as c:
            for path in (f"/api/v1/projects/{self.ids['project']}", f"/api/v1/conversations/{self.ids['conversation']}/messages",
                         f"/api/v1/tasks/{self.ids['task']}", f"/api/v1/skills/{self.ids['skill']}", f"/api/v1/documents/{self.ids['document']}"):
                r = c.get(path, headers=self.a)
                self.assertEqual(r.status_code, 200, (path, r.text[:200]))
            mem = c.get(f"/api/v1/memory/items/{self.ids['memory']}/history", headers=self.a)
            self.assertEqual(mem.status_code, 200, mem.text[:200])
            self.assertIn(MARK, mem.text)

    def test_b_cannot_attach_new_objects_to_a_project(self):
        pid = self.ids["project"]
        attempts = [
            ("/api/v1/conversations", {"project_id": pid, "title": "x"}),
            ("/api/v1/tasks", {"project_id": pid, "title": "x"}),
            ("/api/v1/memory/items", {"project_id": pid, "subject": "Cross tenant probe", "memory_type": "semantic", "content": "Prefers morning meetings on Tuesdays", "source": "chat"}),
            ("/api/v1/documents/upload", {"project_id": pid, "filename": "a.txt", "mime_type": "text/plain", "content_base64": base64.b64encode(b"hello").decode()}),
        ]
        for path, body in attempts:
            self._reset()
            with TestClient(app, raise_server_exceptions=False) as c:
                r = c.post(path, json=body, headers=self.b)
            self.assertIn(r.status_code, (400, 403, 404, 422), (path, r.status_code, r.text[:200]))

    def test_b_lists_never_contain_a_data(self):
        self._reset()
        with TestClient(app, raise_server_exceptions=False) as c:
            for route in app.routes:
                methods = getattr(route, "methods", None)
                if not methods or "GET" not in methods or "{" in route.path or not route.path.startswith("/api/v1/"):
                    continue
                if route.path.startswith(("/api/v1/auth/google", "/api/v1/integrations/google")):
                    continue
                self._reset()
                r = c.get(route.path, headers=self.b)
                self.assertNotIn(MARK, r.text, route.path)
                self.assertLess(r.status_code, 500, route.path)


if __name__ == "__main__":
    unittest.main()
