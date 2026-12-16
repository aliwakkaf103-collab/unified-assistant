"""Unified-assistant slice 2: active-conversation policy for a linked Telegram chat.

Policy under test:
- an unpinned linked chat continues the user's most recently active
  conversation (start on web, continue on Telegram);
- once pinned, the chat stays on that conversation even when a newer web
  conversation appears;
- /new opens a fresh conversation and pins the chat to it.

Synthetic identities, stubbed model, no network or credentials.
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

NOW = "2026-12-12T00:00:00Z"
CHAT_ID = 5151


def _req() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})


def _update(uid: int, text: str) -> dict:
    return {"update_id": uid, "message": {"text": text, "chat": {"id": CHAT_ID, "type": "private"}}}


class TestActiveConversationPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "unify-active"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Active",
                "tenant_name": "Active WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        cls.slug = slug
        with db_session() as c:
            cls.user_id = str(c.execute("SELECT id FROM users WHERE email = ?", (f"{slug}@example.test",)).fetchone()["id"])
            cls.tenant_id = str(c.execute("SELECT id FROM tenants WHERE slug = ?", (slug,)).fetchone()["id"])
            c.execute(
                "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("lc-active", cls.tenant_id, cls.user_id, hash_token("LINKCODE2"), "2999-01-01T00:00:00Z", NOW),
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

    def _new_web_conversation(self, title: str) -> str:
        projects = self.client.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        conv = self.client.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": title}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        return conv.json()["data"]["id"]

    def _post_web(self, conv_id: str, text: str) -> None:
        posted = self.client.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": text}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)

    def _web_texts(self, conv_id: str) -> list[str]:
        msgs = self.client.get(f"/api/v1/conversations/{conv_id}/messages", headers=self.headers).json()["data"]["items"]
        return [m["content"] for m in msgs]

    def _linked_conv(self) -> str | None:
        with db_session() as c:
            row = c.execute("SELECT conversation_id FROM telegram_links WHERE tenant_id = ? AND revoked_at IS NULL", (self.tenant_id,)).fetchone()
        return str(row["conversation_id"]) if row and row["conversation_id"] else None

    def test_policy_follow_latest_then_pin_then_new(self) -> None:
        with db_session() as c:
            baseline = int(c.execute("SELECT COUNT(*) AS n FROM conversations WHERE tenant_id = ?", (self.tenant_id,)).fetchone()["n"])
        self.assertEqual(self._telegram_turn(950, "/start LINKCODE2"), "linked")

        # Unpinned chat continues the most recently active web conversation.
        conv_a = self._new_web_conversation("web-a")
        self._post_web(conv_a, "web turn one")
        self.assertEqual(self._telegram_turn(951, "أول رسالة تيليغرام"), "replied")
        self.assertEqual(self._linked_conv(), conv_a)
        self.assertIn("أول رسالة تيليغرام", self._web_texts(conv_a))

        # Pinned: a newer web conversation does not steal the Telegram chat.
        conv_b = self._new_web_conversation("web-b")
        self._post_web(conv_b, "newer web conversation")
        self.assertEqual(self._telegram_turn(952, "كمان رسالة"), "replied")
        self.assertIn("كمان رسالة", self._web_texts(conv_a))
        self.assertNotIn("كمان رسالة", self._web_texts(conv_b))

        # /new opens and pins a fresh conversation; the next turn lands there.
        tg._remember(str(CHAT_ID), 'owner', 'context belonging to the previous thread')
        tg._remember_pending(str(CHAT_ID), [{"tool":"fixture-not-run","args":{}}])
        self.assertEqual(self._telegram_turn(953, "/new"), "new_conversation")
        self.assertNotIn(str(CHAT_ID),tg._PENDING)
        self.assertEqual(tg._hist(str(CHAT_ID)), '')
        self.assertIn(tg.NEW_CONV_TEXT, [t for _cid, t in self.sent])
        conv_c = self._linked_conv()
        self.assertNotIn(conv_c, (conv_a, conv_b))
        self.assertEqual(self._telegram_turn(954, "بالمحادثة الجديدة"), "replied")
        self.assertIn("بالمحادثة الجديدة", self._web_texts(str(conv_c)))
        self.assertNotIn("بالمحادثة الجديدة", self._web_texts(conv_a))

        with db_session() as c:
            n = c.execute("SELECT COUNT(*) AS n FROM conversations WHERE tenant_id = ?", (self.tenant_id,)).fetchone()["n"]
        self.assertEqual(int(n) - baseline, 3)

    def test_no_prior_conversation_creates_telegram_one(self) -> None:
        # Fresh link + no conversations at all keeps the old behavior: a new
        # "Telegram" conversation is created and pinned.
        conv = self._linked_conv()
        self.assertIsNone(conv)
        with db_session() as c:
            c.execute("DELETE FROM telegram_links WHERE tenant_id = ?", (self.tenant_id,))
            c.execute("DELETE FROM conversations WHERE tenant_id = ?", (self.tenant_id,))
            c.execute(
                "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("lc-active-2", self.tenant_id, self.user_id, hash_token("LINKCODE3"), "2999-01-01T00:00:00Z", NOW),
            )
        self.assertEqual(self._telegram_turn(960, "/start LINKCODE3"), "linked")
        self.assertEqual(self._telegram_turn(961, "مرحبا"), "replied")
        conv = self._linked_conv()
        self.assertIsNotNone(conv)
        self.assertIn("مرحبا", self._web_texts(str(conv)))
        replacement = self._new_web_conversation('independent web thread')
        self._post_web(replacement,'context stays here')
        tg._remember_pending(str(CHAT_ID), [{"tool":"fixture-not-run","args":{}}])
        deleted=self.client.delete(f'/api/v1/conversations/{conv}',headers=self.headers)
        self.assertEqual(deleted.status_code,200)
        self.assertEqual(self._telegram_turn(962,'yes'),'thread_unavailable')
        self.assertNotIn(str(CHAT_ID),tg._PENDING)
        self.assertIn('/new',self.sent[-1][1])
        self.assertNotIn('yes',self._web_texts(replacement))


if __name__ == "__main__":
    unittest.main()
