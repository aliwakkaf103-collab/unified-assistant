"""S14: subscriber own-data scope guard (not wired onto routes)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/policies"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.deps import ApiError, OwnScope, require_subscriber_scope  # noqa: E402
from domain import Role, TenantContext  # noqa: E402


def _ctx(tier: str) -> TenantContext:
    return TenantContext("t1", "u1", Role.MEMBER, "c", "tr", access_tier=tier)


class TestSubscriberScope(unittest.TestCase):
    def test_chat_user_denied(self):
        with self.assertRaises(ApiError) as cm:
            require_subscriber_scope(_ctx("chat_user"))
        self.assertEqual((cm.exception.status_code, cm.exception.code), (403, "POLICY_DENIED"))

    def test_subscriber_and_super_admin_get_own_scope(self):
        for tier in ("subscriber", "super_admin"):
            s = require_subscriber_scope(_ctx(tier))
            self.assertEqual(s, OwnScope(user_id="u1", tenant_id="t1"))

    def test_where_filters_by_caller_user_id(self):
        frag, params = OwnScope("u1", "t1").where("c.owner_id")
        self.assertEqual(frag, " AND c.owner_id = ?")
        self.assertEqual(params, ("u1",))
        with self.assertRaises(ValueError):
            OwnScope("u1", "t1").where("user_id; DROP TABLE users")


if __name__ == "__main__":
    unittest.main()
