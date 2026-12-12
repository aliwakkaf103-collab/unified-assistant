"""Unified-assistant first slice: one synthetic account, one conversation across web and Telegram.

Consolidation proof for merging A30 and Korona into a single project:
- a Telegram webhook turn and a web API turn land in the SAME conversation for
  the same account, in order, through one reply path;
- the tool gateway executes a read-only plugin and refuses an unapproved
  side-effecting one.

Synthetic identities only. No network, credentials, live webhooks, or migrated
data. The model reply path is stubbed so the test is deterministic and
credential-free; provider behavior is covered by the existing suites.
"""
from __future__ import annotations

import itertools
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import Request  # noqa: E402

import app.conversations_api as conv_api  # noqa: E402
from app import telegram_channel as tg  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from app.security import hash_token  # noqa: E402
from providers.tool_gateway import ProductionToolGateway  # noqa: E402

NOW = "2026-12-12T00:00:00Z"
CHAT_ID = 4242


def _req() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})


def _update(uid: int, text: str) -> dict:
    return {"update_id": uid, "message": {"text": text, "chat": {"id": CHAT_ID, "type": "private"}}}


class TestCrossChannelContinuity(unittest.TestCase):
    """One account talks to one assistant conversation from both channels."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-slice"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Unify",
                "tenant_name": "Unify WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        cls.slug = slug
        with db_session() as c:
            row = c.execute("SELECT id FROM users WHERE email = ?", (f"{slug}@example.test",)).fetchone()
            assert row, "registered user must exist"
            cls.user_id = str(row["id"])
            trow = c.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()
            assert trow, "registered tenant must exist"
            cls.tenant_id = str(trow["id"])
            # One-time Telegram link code for the SAME account (bypasses the
            # owner API call; the redeem path under test is unchanged).
            c.execute(
                "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("lc-unify", cls.tenant_id, cls.user_id, hash_token("LINKCODE1"), "2999-01-01T00:00:00Z", NOW),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        self.sent: list[tuple[str, str]] = []
        tg._seen_updates.clear()
        self._counter = itertools.count(1)

        def _stub_reply(conn, tenant_id, conversation_id, user_id=None):
            return (f"stub-reply-{next(self._counter)}", [])

        self._patches = [
            mock.patch.object(conv_api, "_generate_chat_reply", side_effect=_stub_reply),
            mock.patch.object(conv_api, "maybe_autotitle", return_value=None),
            mock.patch.object(conv_api, "_extract_memory_candidates", return_value=[]),
            # Keep the slice on the shared chat path; the owner planner is
            # covered by its own tests and needs device fixtures.
            mock.patch.object(tg, "_try_phone", return_value=None),
            mock.patch.object(tg, "send_typing", lambda *a, **k: None),
        ]
        for p in self._patches:
            p.start()
            self.addCleanup(p.stop)

    def send(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))

    def _telegram_turn(self, uid: int, text: str) -> str:
        return tg.process_update(_update(uid, text), self.slug, _req(), self.send)

    def test_one_conversation_across_web_and_telegram(self) -> None:
        # 1. Link the Telegram chat to the same account.
        self.assertEqual(self._telegram_turn(900, "/start LINKCODE1"), "linked")

        # 2. First turn arrives over Telegram: creates the shared conversation.
        self.assertEqual(self._telegram_turn(901, "مرحبا من تيليغرام"), "replied")

        # 3. The same conversation is visible from the web with the Telegram turn in it.
        convs = self.client.get("/api/v1/conversations", headers=self.headers).json()["data"]["items"]
        tg_conv = next(c for c in convs if c["title"] == "Telegram")
        conv_id = tg_conv["id"]
        msgs = self.client.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers).json()["data"]["items"]
        self.assertEqual([m["sender_type"] for m in msgs], ["user", "agent"])
        self.assertEqual(msgs[0]["content"], "مرحبا من تيليغرام")

        # 4. A web turn continues the SAME conversation.
        posted = self.client.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hello from web"}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        self.assertEqual(posted.json()["data"]["reply_status"], "sent")

        # 5. The next Telegram turn lands in the same conversation, not a new one.
        self.assertEqual(self._telegram_turn(902, "شو كنت عم قلك؟"), "replied")

        with db_session() as c:
            n_convs = c.execute("SELECT COUNT(*) AS n FROM conversations WHERE tenant_id = ?", (self.tenant_id,)).fetchone()["n"]
            rows = c.execute(
                "SELECT sender_type, content FROM messages WHERE tenant_id = ? AND conversation_id = ? ORDER BY sequence_no",
                (self.tenant_id, conv_id),
            ).fetchall()
        self.assertEqual(int(n_convs), 1, "both channels must share a single conversation")
        self.assertEqual([r["sender_type"] for r in rows], ["user", "agent"] * 3)
        self.assertEqual(
            [r["content"] for r in rows],
            ["مرحبا من تيليغرام", "stub-reply-1", "hello from web", "stub-reply-2", "شو كنت عم قلك؟", "stub-reply-3"],
        )
        # Telegram got both of its replies delivered through the outbound stub.
        self.assertEqual([t for _cid, t in self.sent if t.startswith("stub-reply")], ["stub-reply-1", "stub-reply-3"])


class TestPluginScopeSlice(unittest.TestCase):
    """The shared tool gateway runs a read-only plugin and gates writes."""

    def test_read_only_plugin_executes(self) -> None:
        gw = ProductionToolGateway()
        out = gw.execute("calculator", {"expression": "2+2"}, tenant_id="unify-slice", allowed_tools={"calculator"})
        self.assertTrue(out.ok, out.error)
        self.assertEqual(out.output["result"], 4.0)

    def test_write_plugin_requires_explicit_approval(self) -> None:
        gw = ProductionToolGateway()
        out = gw.execute(
            "external_notify",
            {"recipient": "someone@example.test", "message": "hi"},
            tenant_id="unify-slice",
            allowed_tools={"external_notify"},
        )
        self.assertFalse(out.ok)
        self.assertTrue(out.requires_approval)

    def test_plugin_outside_allowlist_is_denied(self) -> None:
        gw = ProductionToolGateway()
        out = gw.execute("calculator", {"expression": "1+1"}, tenant_id="unify-slice", allowed_tools=set())
        self.assertFalse(out.ok)
        self.assertIn("allowlist", out.error or "")


if __name__ == "__main__":
    unittest.main()
