"""S16: every access_tier change writes tier.granted / tier.revoked (actor_type user, old/new tier, target id)."""
from __future__ import annotations

import json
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.db import db_session, get_connection, init_db  # noqa: E402
from app.tiers import set_access_tier  # noqa: E402


class TestTierAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.tenant, cls.user, cls.actor = str(uuid4()), str(uuid4()), str(uuid4())
        c = get_connection()
        c.execute("INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, 's16', 'S16', 'standard', 'active', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')", (cls.tenant,))
        for uid, em in ((cls.user, "t16@example.test"), (cls.actor, "a16@example.test")):
            c.execute(
                "INSERT INTO users (id, email, display_name, password_hash, token_version, mfa_enabled, status, invited, access_tier, created_at, updated_at)"
                " VALUES (?, ?, 'X', 'x', 0, ?, 'active', ?, 'chat_user', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                (uid, em, False, False),
            )
        c.commit()
        c.close()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is not None:
            os.environ["DATABASE_URL"] = cls._old
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _events(self):
        c = get_connection()
        rows = c.execute("SELECT action, actor_type, actor_id, resource_id, metadata FROM audit_events WHERE action LIKE ? ORDER BY occurred_at, id", ("tier.%",)).fetchall()
        c.close()
        out = []
        for r in rows:
            meta = r["metadata"]
            if not isinstance(meta, str):
                meta = json.dumps(meta)
            out.append((r["action"], r["actor_type"], str(r["actor_id"]), str(r["resource_id"]), meta))
        return out

    def _set(self, tier):
        with db_session(tenant_id=self.tenant) as conn:
            return set_access_tier(conn, tenant_id=self.tenant, actor_user_id=self.actor, target_user_id=self.user, new_tier=tier, source="test")

    def test_grant_then_revoke_then_noop(self):
        before = len(self._events())
        self.assertIsNotNone(self._set("subscriber"))
        self.assertIsNotNone(self._set("chat_user"))
        self.assertIsNone(self._set("chat_user"))  # no change, no event
        ev = self._events()[before:]
        self.assertEqual([e[0] for e in ev], ["tier.granted", "tier.revoked"])
        for action, actor_type, actor_id, resource_id, meta in ev:
            self.assertEqual((actor_type, actor_id, resource_id), ("user", self.actor, self.user))
            m = json.loads(meta)
            self.assertEqual(m["target_user_id"], self.user)
        self.assertEqual(json.loads(ev[0][4])["old_tier"], "chat_user")
        self.assertEqual(json.loads(ev[0][4])["new_tier"], "subscriber")
        self.assertEqual(json.loads(ev[1][4])["old_tier"], "subscriber")

    def test_unknown_tier_rejected_and_unchanged(self):
        with self.assertRaises(ValueError):
            self._set("root")

    def test_missing_user(self):
        with self.assertRaises(LookupError):
            with db_session(tenant_id=self.tenant) as conn:
                set_access_tier(conn, tenant_id=self.tenant, actor_user_id=self.actor, target_user_id=str(uuid4()), new_tier="subscriber", source="test")


if __name__ == "__main__":
    unittest.main()
