"""S15: chat-user scope guard (not wired onto routes)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/policies"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.deps import ApiError, CHAT_USER_AREAS, require_chat_user_scope  # noqa: E402
from domain import Role, TenantContext  # noqa: E402


def _ctx(tier: str) -> TenantContext:
    return TenantContext("t1", "u1", Role.MEMBER, "c", "tr", access_tier=tier)


class TestChatUserScope(unittest.TestCase):
    def test_chat_user_allowed_areas(self):
        self.assertEqual(CHAT_USER_AREAS, {"chat", "memory_own"})
        for area in CHAT_USER_AREAS:
            ctx = _ctx("chat_user")
            self.assertIs(require_chat_user_scope(area)(ctx), ctx)

    def test_chat_user_denied_elsewhere(self):
        for area in ("contacts", "documents", "integrations", "admin"):
            with self.assertRaises(ApiError) as cm:
                require_chat_user_scope(area)(_ctx("chat_user"))
            self.assertEqual(cm.exception.status_code, 403)

    def test_higher_tiers_not_limited(self):
        for tier in ("subscriber", "super_admin"):
            ctx = _ctx(tier)
            self.assertIs(require_chat_user_scope("contacts")(ctx), ctx)


if __name__ == "__main__":
    unittest.main()
