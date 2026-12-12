"""S14/S15 route wiring.

S15 (require_chat_user_scope) is wired onto every Conversations-tagged route (area "chat")
and every Memory-tagged route (area "memory_own"). This is provably behavior-neutral:
chat_user accounts are allowed in both areas and higher tiers are never restricted by the
guard, so no current request changes outcome. The wiring locks the area assignment in place
for the future tier model (ADR-0002).

S14 (require_subscriber_scope) is deliberately NOT wired onto contacts or notifications
preference routes: every account is chat_user until the ADR-0002 backfill, so enforcing it
would 403 all current users. The op allows wiring only when behavior does not change.
"""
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

from app.db import db_session, init_db  # noqa: E402
from app.deps import ApiError, require_chat_user_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from domain import Role, TenantContext  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import login, register  # noqa: E402


def _scope_areas(route) -> set[str]:
    """Areas guarded by require_chat_user_scope checkers on one route (decorator + signature deps)."""
    areas: set[str] = set()
    deps = list(getattr(route, "dependencies", []))
    dependant = getattr(route, "dependant", None)
    if dependant is not None:
        deps += list(getattr(dependant, "dependencies", []))
    for dep in deps:
        call = getattr(dep, "call", None)
        if call is not None and getattr(call, "__qualname__", "").startswith("require_chat_user_scope"):
            for cell in call.__closure__ or ():
                if cell.cell_contents in ("chat", "memory_own"):
                    areas.add(cell.cell_contents)
    return areas


class TestScopeWiring(unittest.TestCase):
    def test_every_conversations_route_carries_chat_scope(self):
        routes = [r for r in app.routes if "Conversations" in (getattr(r, "tags", None) or [])]
        self.assertGreaterEqual(len(routes), 14)
        for r in routes:
            self.assertIn("chat", _scope_areas(r), getattr(r, "path", r))

    def test_every_memory_route_carries_memory_own_scope(self):
        routes = [r for r in app.routes if "Memory" in (getattr(r, "tags", None) or [])]
        self.assertGreaterEqual(len(routes), 9)
        for r in routes:
            self.assertIn("memory_own", _scope_areas(r), getattr(r, "path", r))

    def test_guard_still_denies_chat_user_outside_allowed_areas(self):
        ctx = TenantContext("t1", "u1", Role.MEMBER, "c", "tr", access_tier="chat_user")
        require_chat_user_scope("chat")(ctx)  # allowed area: no raise
        require_chat_user_scope("memory_own")(ctx)
        with self.assertRaises(ApiError) as cm:
            require_chat_user_scope("tasks")(ctx)
        self.assertEqual((cm.exception.status_code, cm.exception.code), (403, "POLICY_DENIED"))

    def test_contacts_and_notifications_stay_unwired_for_now(self):
        # S14 pin: these routes must NOT gain require_subscriber_scope until the ADR-0002
        # backfill lifts accounts off chat_user, or every current account gets 403.
        for r in app.routes:
            path = getattr(r, "path", "")
            if path.startswith(("/api/v1/contacts", "/api/v1/notifications")):
                for dep in list(getattr(r, "dependencies", [])) + list(getattr(getattr(r, "dependant", None), "dependencies", []) or []):
                    name = getattr(getattr(dep, "call", None), "__qualname__", "")
                    self.assertFalse(name.startswith("require_subscriber_scope"), path)


class TestChatUserBehaviorUnchanged(unittest.TestCase):
    """The default tier (chat_user) must still reach chat, own memory, contacts, notifications and tasks."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "s1415user")
        cls.sess = login(app, "s1415user@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        cls.tier = me["user"].get("access_tier")
        with db_session(tenant_id=cls.tid) as conn:
            conn.set_user_context(me["user"]["id"])
            cls.pid = str(conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (cls.tid,)).fetchone()["id"])

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db is not None:
            os.environ["DATABASE_URL"] = cls._old_db

    def test_default_tier_is_chat_user(self):
        self.assertEqual(self.tier, "chat_user")

    def test_chat_routes_still_work(self):
        h = self.sess["h"]
        r = self.client.post("/api/v1/conversations", headers=h, json={"title": "s14s15", "project_id": self.pid})
        self.assertEqual(r.status_code, 201, r.text)
        cid = r.json()["data"]["id"]
        r = self.client.post(f"/api/v1/conversations/{cid}/messages", headers=h, json={"content": "hello scope"})
        self.assertEqual(r.status_code, 202, r.text)
        self.assertEqual(self.client.get(f"/api/v1/conversations/{cid}/messages", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/conversations", headers=h).status_code, 200)

    def test_memory_routes_still_work(self):
        h = self.sess["h"]
        self.assertEqual(self.client.get("/api/v1/memory/search?q=test", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/memory/export", headers=h).status_code, 200)

    def test_unwired_areas_still_work(self):
        h = self.sess["h"]
        self.assertEqual(self.client.get("/api/v1/contacts", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/notifications", headers=h).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/tasks", headers=h).status_code, 200)


if __name__ == "__main__":
    unittest.main()
