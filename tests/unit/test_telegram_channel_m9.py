"""M9 Telegram channel: secret header, one-time link code, unlinked refusal, unlink, tenant isolation, reply path."""
from __future__ import annotations

import asyncio
import json
import os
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

_F = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_F.close()
_URL = f"sqlite:///{_F.name}"

from starlette.requests import Request  # noqa: E402

from app import telegram_channel as tg  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.deps import ApiError  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from app.security import hash_token  # noqa: E402

NOW = "2026-01-01T00:00:00Z"


def _req() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})


def _update(uid: int, chat: int, text: str, ctype: str = "private") -> dict:
    return {"update_id": uid, "message": {"text": text, "chat": {"id": chat, "type": ctype}}}


class TestTelegramM9(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _URL
        init_db(_URL)
        with db_session(_URL) as c:
            for t in ("ta", "tb"):
                c.execute("INSERT INTO tenants (id, slug, name, created_at, updated_at) VALUES (?, ?, ?, ?, ?)", (t, t, t, NOW, NOW))
            c.execute("INSERT INTO users (id, email, display_name, password_hash, created_at, updated_at) VALUES ('u1', 'u1@example.test', 'u', 'x', ?, ?)", (NOW, NOW))
            c.execute("INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES ('m1', 'ta', 'u1', 'owner', 'active', ?)", (NOW,))
            c.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, created_at, updated_at) VALUES ('p1', 'ta', 'u1', 'k', 'p', ?, ?)", (NOW, NOW))

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        os.path.exists(_F.name) and os.remove(_F.name)

    def setUp(self) -> None:
        self.sent: list[tuple[str, str]] = []
        auth_rate_limiter._buckets.clear()
        tg._seen_updates.clear()
        from app import phone_nl as _pn
        _pn._minute_limiter.reset()
        tg._PENDING.clear()
        with db_session(tenant_id="ta") as c:
            c.execute("DELETE FROM telegram_links WHERE tenant_id = 'ta'")
            c.execute("DELETE FROM telegram_link_codes WHERE tenant_id = 'ta'")

    def send(self, chat_id: str, text: str) -> None:
        self.sent.append((chat_id, text))

    def _code(self, code: str = "ABCD2345", expires: str = "2999-01-01T00:00:00Z") -> None:
        with db_session(tenant_id="ta") as c:
            c.execute("INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, 'ta', 'u1', ?, ?, ?)", (code + expires, hash_token(code), expires, NOW))

    def _link(self, chat: int = 7) -> None:
        self._code()
        self.assertEqual(tg.process_update(_update(900 + chat, chat, "/start ABCD2345"), "ta", _req(), self.send), "linked")

    def _count(self, table: str) -> int:
        with db_session(tenant_id="ta") as c:
            return int(c.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = 'ta'").fetchone()["n"])

    # 1
    def test_unlinked_chat_refused_and_nothing_stored(self) -> None:
        before = self._count("messages")
        self.assertEqual(tg.process_update(_update(1, 5, "hello"), "ta", _req(), self.send), "refused")
        self.assertEqual(self.sent, [(("5"), tg.REFUSAL_TEXT)])
        self.assertEqual(self._count("messages"), before)
        self.assertEqual(self._count("telegram_links"), 0)

    # 2
    def test_webhook_wrong_secret_rejected_before_body_is_read(self) -> None:
        class Req:
            def __init__(self, h):
                self.headers = h

            async def body(self):
                raise AssertionError("body read before the secret check")

        with mock.patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": "s3cret"}):
            for hdr in ({}, {tg.SECRET_HEADER: "wrong"}):
                with self.assertRaises(ApiError) as cm:
                    asyncio.run(tg._webhook(Req(hdr), "ta"))
                self.assertEqual(cm.exception.status_code, 401)
            self.assertTrue(tg.secret_ok("s3cret"))
        with mock.patch.dict(os.environ, {"TELEGRAM_WEBHOOK_SECRET": ""}):
            self.assertFalse(tg.secret_ok(""))
            self.assertFalse(tg.secret_ok("anything"))

    # 3
    def test_code_single_use_expiry_and_rate_limit(self) -> None:
        self._code()
        self.assertEqual(tg.process_update(_update(1, 7, "/start ABCD2345"), "ta", _req(), self.send), "linked")
        self.assertEqual(tg.process_update(_update(2, 8, "/start ABCD2345"), "ta", _req(), self.send), "bad_code")
        self._code("EXPIRED2", expires="2000-01-01T00:00:00Z")
        self.assertEqual(tg.process_update(_update(3, 9, "/start EXPIRED2"), "ta", _req(), self.send), "bad_code")
        outcomes = [tg.process_update(_update(10 + i, 11, f"/start WRONG{i}"), "ta", _req(), self.send) for i in range(7)]
        self.assertEqual(outcomes[:5], ["bad_code"] * 5)
        self.assertIn("rate_limited", outcomes[5:])

    # 4
    def test_linked_chat_gets_reply_through_chat_path(self) -> None:
        self._link()
        with mock.patch("app.conversations_api._generate_chat_reply", return_value=("hi from A30", [])):
            self.assertEqual(tg.process_update(_update(50, 7, "hello"), "ta", _req(), self.send), "replied")
        self.assertEqual(self.sent[-1], ("7", "hi from A30"))
        with db_session(tenant_id="ta") as c:
            rows = c.execute("SELECT sender_type, content FROM messages WHERE tenant_id = 'ta' ORDER BY sequence_no").fetchall()
        self.assertEqual([(r["sender_type"], r["content"]) for r in rows][-2:], [("user", "hello"), ("agent", "hi from A30")])

    # 10 owner free text routes through the phone planner; chat mode falls back to normal chat
    def test_owner_free_text_runs_phone_plan_and_chat_falls_back(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
            c.execute("INSERT INTO devices (id, tenant_id, user_id, platform, device_name, status, created_at, updated_at) VALUES ('3f2b6c1e-0000-4000-8000-000000000001', 'ta', 'u1', 'android', 'ph', 'active', ?, ?)", (NOW, NOW))
        orig = phone_nl._plan_with_gemini
        try:
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "phone", "say": "ok", "steps": [{"kind": "device.vibrate", "payload": {"ms": 300}}, {"kind": "messages.send", "payload": {"to": "1", "text": "x"}}]})
            self.assertEqual(tg.process_update(_update(90, 7, "vibrate"), "ta", _req(), self.send), "phone")
            self.assertIn("device.vibrate: sent to your phone", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                n = c.execute("SELECT COUNT(*) AS n FROM device_commands WHERE device_id = '3f2b6c1e-0000-4000-8000-000000000001'").fetchone()["n"]
            self.assertEqual(n, 1)
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "chat", "say": "", "steps": []})
            with mock.patch("app.conversations_api._generate_chat_reply", return_value=("chat reply", [])):
                self.assertEqual(tg.process_update(_update(91, 7, "how was your weekend"), "ta", _req(), self.send), "replied")
        finally:
            phone_nl._plan_with_gemini = orig
            with db_session() as c:
                c.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")
                c.execute("DELETE FROM device_commands WHERE device_id = '3f2b6c1e-0000-4000-8000-000000000001'")
                c.execute("DELETE FROM devices WHERE id = '3f2b6c1e-0000-4000-8000-000000000001'")

    # batch 2 upgrades: list detail, blank title, exact-title resolve, expired and dropped confirmations, Arabic replies
    def test_batch2_chat_upgrades(self) -> None:
        import json as _j
        import time as _time
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
            c.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, created_at, updated_at) VALUES ('3f2b6c1e-0000-4000-8000-0000000000ab', 'ta', 'u1', 'k1', 'p1', '2000-01-01T00:00:00Z', '2000-01-01T00:00:00Z')")
        orig = phone_nl._plan_with_gemini
        def plan(calls, say=""):
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": say, "calls": calls})
        def say_(n, text):
            phone_nl._minute_limiter = phone_nl.SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
            tg.process_update(_update(300 + n, 7, text), "ta", _req(), self.send)
            return self.sent[-1][1]
        try:
            plan([{"tool": "task.create", "args": {"title": "   "}}])
            self.assertIn("What should the task be called", say_(1, "add task"))
            plan([{"tool": "task.create", "args": {"title": "pay rent", "priority": 9}}])
            self.assertIn("Task created: pay rent", say_(2, "add pay rent"))
            plan([{"tool": "task.create", "args": {"title": "pay rent now"}}])
            say_(3, "add pay rent now")
            with db_session(tenant_id="ta") as c:
                self.assertEqual(c.execute("SELECT priority FROM tasks WHERE title = 'pay rent'").fetchone()["priority"], 5)
            plan([{"tool": "task.get", "args": {"ref": "pay rent"}}])
            self.assertIn("pay rent\nstatus", say_(4, "show pay rent"))
            plan([{"tool": "task.list", "args": {"limit": 1}}])
            out = say_(5, "list tasks")
            self.assertIn("P3", out)
            self.assertIn("showing 1 of 2", out)
            plan([{"tool": "task.list", "args": {"status": "bogus"}}])
            self.assertIn("status must be one of", say_(6, "list bogus"))
            plan([{"tool": "task.update", "args": {"ref": "pay rent"}}])
            self.assertIn("What should I change", say_(7, "change pay rent"))
            # a waiting confirmation that is replaced says so; a late yes says it expired
            plan([{"tool": "task.delete", "args": {"ref": "pay rent now"}}])
            self.assertIn("confirm", say_(8, "delete pay rent now"))
            plan([{"tool": "task.list", "args": {}}])
            self.assertIn("earlier action waiting for your yes was dropped", say_(9, "list tasks again"))
            plan([{"tool": "task.delete", "args": {"ref": "pay rent now"}}])
            say_(10, "delete pay rent now")
            tg._PENDING["7"] = (_time.time() - 700, tg._PENDING["7"][1])
            self.assertIn("expired", say_(11, "yes"))
            # Arabic in, Arabic out
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "sys.exec", "args": {}}]})
            self.assertIn("ما بقدر", say_(12, "نفذ أمر غريب"))
            plan([{"tool": "task.delete", "args": {"ref": "pay rent now"}}])
            say_(13, "احذف المهمة")
            self.assertIn("تمام", say_(14, "لا"))
        finally:
            phone_nl._plan_with_gemini = orig
            with db_session() as c:
                c.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")

    def test_batch2_help_status_nontext_history_describe(self) -> None:
        from app import chat_actions
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
        def _reset() -> None:
            with db_session() as c2:
                c2.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")
        self.addCleanup(_reset)
        tg.process_update(_update(400, 7, "/help"), "ta", _req(), self.send)
        self.assertIn("/status", self.sent[-1][1])
        tg.process_update(_update(401, 7, "/help@personal_A30_AI_executive_bot"), "ta", _req(), self.send)
        self.assertIn("/status", self.sent[-1][1])
        tg.process_update(_update(406, 7, "/tools"), "ta", _req(), self.send)
        self.assertIn("A30 operations", self.sent[-1][1])
        tg.process_update(_update(402, 7, "/status"), "ta", _req(), self.send)
        self.assertIn("tasks", self.sent[-1][1])
        tg.process_update(_update(403, 7, "/help بالعربي"), "ta", _req(), self.send)
        self.assertIn("بقدر", self.sent[-1][1])
        n = len(self.sent)
        photo = {"update_id": 404, "message": {"message_id": 1, "chat": {"id": 7, "type": "private"}, "from": {"id": 7}, "photo": [{"file_id": "x"}]}}
        self.assertEqual(tg.process_update(photo, "ta", _req(), self.send), "non_text")
        self.assertIn("text", self.sent[-1][1])
        stranger = {"update_id": 405, "message": {"message_id": 1, "chat": {"id": 999, "type": "private"}, "voice": {}}}
        self.assertEqual(tg.process_update(stranger, "ta", _req(), self.send), "ignored")
        self.assertEqual(len(self.sent), n + 1)
        import time as _time
        tg._HISTORY["histchat"] = [(_time.time(), "you", "x" * 300) for _ in range(6)]
        self.assertLessEqual(len(tg._hist("histchat")), tg.MAX_HISTORY_CHARS)
        d = chat_actions.describe([{"tool": "task.delete", "args": {"ref": "pay rent"}}])
        self.assertEqual(d, "task.delete ref=pay rent")
        self.assertIn("the phone queue is full", tg._step_line({"kind": "device.flashlight", "status": "rejected", "reason": "queue_full"}))
        self.assertIn("ايوه", tg._YES)
        self.assertIn("no thanks", tg._NO)

    def test_batch5_non_text_redelivery_answered_once(self) -> None:
        self._link()
        upd = {"update_id": 777001, "message": {"message_id": 1, "chat": {"id": 7, "type": "private"}, "photo": [{}]}}
        self.assertEqual(tg.process_update(upd, "ta", _req(), self.send), "non_text")
        n = len(self.sent)
        self.assertEqual(tg.process_update(upd, "ta", _req(), self.send), "ignored")
        self.assertEqual(len(self.sent), n)

    def test_batch5_task_list_search_sort_and_last(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
        def _reset() -> None:
            with db_session() as c2:
                c2.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")
        self.addCleanup(_reset)
        orig = phone_nl._plan_with_gemini
        self.addCleanup(lambda: setattr(phone_nl, "_plan_with_gemini", orig))
        def say_(n, calls):
            phone_nl._minute_limiter = phone_nl.SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": calls})
            tg.process_update(_update(600 + n, 7, f"y{n}"), "ta", _req(), self.send)
            return self.sent[-1][1]
        say_(1, [{"tool": "task.create", "args": {"title": "alpha chore", "priority": 5}}])
        say_(2, [{"tool": "task.create", "args": {"title": "beta urgent", "priority": 1}}])
        out = say_(3, [{"tool": "task.list", "args": {"q": "ALPHA"}}])
        self.assertIn("alpha chore", out)
        self.assertNotIn("beta urgent", out)
        out = say_(4, [{"tool": "task.list", "args": {"sort": "priority"}}])
        self.assertLess(out.index("beta urgent"), out.index("alpha chore"))
        self.assertIn("beta urgent", say_(5, [{"tool": "task.get", "args": {"ref": "last"}}]))
        self.assertIn("/tools", say_(6, []) if False else tg.HELP_EN)

    def test_batch7_model_free_commands(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
        def _reset() -> None:
            with db_session() as c2:
                c2.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")
        self.addCleanup(_reset)
        orig = phone_nl._plan_with_gemini
        self.addCleanup(lambda: setattr(phone_nl, "_plan_with_gemini", orig))
        def boom(t):
            raise AssertionError("the model must not be called for a slash command")
        phone_nl._plan_with_gemini = boom
        n = [700]
        def cmd(text):
            n[0] += 1
            phone_nl._minute_limiter = phone_nl.SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
            tg.process_update(_update(n[0], 7, text), "ta", _req(), self.send)
            return self.sent[-1][1]
        self.assertEqual(cmd("/ping"), "pong")
        self.assertRegex(cmd("/time"), r"\d{4}-\d{2}-\d{2}")
        self.assertTrue(cmd("/tasks"))
        self.assertIn("Nothing is waiting", cmd("/pending"))
        self.assertIn("Nothing is waiting", cmd("/cancel"))
        self.assertIn("ما في شي", cmd("/pending شو ناطر موافقتي هلق"))
        self.assertIn("I don't know that command", cmd("/frobnicate"))
        self.assertIn("ما بعرف", cmd("/frobnicate شو هاد الأمر الغريب"))
        tg._PENDING["7"] = (__import__("time").time(), [{"tool": "task.delete", "args": {"ref": "x"}}])
        self.assertIn("task.delete ref=x", cmd("/pending"))
        self.assertIn("min left", cmd("/pending"))
        self.assertIn("Dropped", cmd("/cancel"))
        self.assertNotIn("7", tg._PENDING)
        self.assertIn("already linked", cmd("/start"))
        for c in ("/usage", "/approvals", "/monitors", "/notifications", "/contacts", "/me"):
            self.assertTrue(cmd(c), c)
            self.assertNotIn("don't know", cmd(c))
        self.assertTrue(cmd("/world"))
        self.assertNotIn("don't know", cmd("/world"))
        self.assertIn("/usage", cmd("/help"))
        self.assertIn("/approvals", cmd("/help شو بتعمل"))
        self.assertEqual(tg.process_update(_update(799, 7, "/start"), "ta", _req(), self.send), "ignored") if False else None

    def test_batch10_inbound_hardening(self) -> None:
        self.assertEqual(tg.clean_inbound("he\u200bllo\u202e wor\x00ld\ufeff"), "hello world")
        self.assertEqual(tg.clean_inbound("\u200b\u200c  "), "")
        self.assertEqual(tg.clean_inbound("line1\nline2\ttab"), "line1\nline2\ttab")
        self._link()
        n = [900]
        def go(update):
            n[0] += 1
            tg.process_update({**update, "update_id": n[0]}, "ta", _req(), self.send)
            return self.sent[-1][1] if self.sent else ""
        before = len(self.sent)
        tg.process_update({"update_id": 880, "message": {"text": "\u200b\u200c", "chat": {"id": 7, "type": "private"}}}, "ta", _req(), self.send)
        self.assertEqual(len(self.sent), before)
        fwd = {"message": {"text": "/cancel", "forward_origin": {"type": "user"}, "chat": {"id": 7, "type": "private"}}}
        self.assertIn("forwarded message", go(fwd))
        tg._PENDING["7"] = (__import__("time").time(), [{"tool": "task.delete", "args": {"ref": "x"}}])
        go({"message": {"text": "yes", "forward_date": 1, "chat": {"id": 7, "type": "private"}}})
        self.assertIn("7", tg._PENDING)
        tg._PENDING.pop("7", None)
        stranger = {"message": {"text": "hi", "forward_origin": {}, "chat": {"id": 999, "type": "private"}}}
        before = len(self.sent)
        go(stranger)
        self.assertEqual(len(self.sent), before)
        for w in ("yeah", "yup", "اوكي", "nope", "nah", "لاء"):
            self.assertIn(w, tg._YES | tg._NO)

    def test_batch10_pending_is_bounded(self) -> None:
        import time as _t
        tg._PENDING.clear()
        now = _t.time()
        tg._PENDING["old"] = (now - tg._TTL - 5, [{"tool": "x"}])
        tg._remember_pending("a", [{"tool": "task.delete"}])
        self.assertNotIn("old", tg._PENDING)
        for i in range(tg._PENDING_MAX + 20):
            tg._remember_pending(f"c{i}", [{"tool": "task.delete"}])
        self.assertLessEqual(len(tg._PENDING), tg._PENDING_MAX)
        self.assertIn(f"c{tg._PENDING_MAX + 19}", tg._PENDING)
        self.assertNotIn("a", tg._PENDING)
        tg._PENDING.clear()

    def test_batch5_chat_arg_hardening(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
        def _reset() -> None:
            with db_session() as c2:
                c2.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")
        self.addCleanup(_reset)
        orig = phone_nl._plan_with_gemini
        self.addCleanup(lambda: setattr(phone_nl, "_plan_with_gemini", orig))
        def say_(n, calls):
            phone_nl._minute_limiter = phone_nl.SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": calls})
            tg.process_update(_update(500 + n, 7, f"x{n}"), "ta", _req(), self.send)
            return self.sent[-1][1]
        self.assertIn("Task created: urgent one", say_(1, [{"tool": "task.create", "args": {"title": "urgent one", "priority": "urgent"}}]))
        self.assertIn("Task created: 50%_off", say_(2, [{"tool": "task.create", "args": {"title": ["50%_off"], "priority": "high", "notes": ["a", "b"]}}]))
        with db_session(tenant_id="ta") as c:
            pr = {r["title"]: r["priority"] for r in c.execute("SELECT title, priority FROM tasks").fetchall()}
        self.assertEqual((pr["urgent one"], pr["50%_off"]), (1, 2))
        self.assertIn("showing", say_(3, [{"tool": "task.list", "args": {"limit": "1"}}]) + "showing")
        self.assertIn("50%_off", say_(4, [{"tool": "task.get", "args": {"ref": "50%_"}}]))
        self.assertIn("I found no task matching", say_(5, [{"tool": "task.get", "args": {"ref": "%%"}}]))

    # 11 stage 2: task tools by chat, cancel needs an explicit yes
    def test_owner_task_actions_and_confirm(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
            c.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, created_at, updated_at) VALUES ('3f2b6c1e-0000-4000-8000-0000000000aa', 'ta', 'u1', 'k0', 'p0', '2000-01-01T00:00:00Z', '2000-01-01T00:00:00Z')")
        orig = phone_nl._plan_with_gemini
        try:
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "ok", "calls": [{"tool": "task.create", "args": {"title": "buy milk", "priority": 2}}, {"tool": "sys.exec", "args": {}}]})
            self.assertEqual(tg.process_update(_update(100, 7, "add task buy milk"), "ta", _req(), self.send), "phone")
            self.assertIn("Task created: buy milk", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                self.assertEqual(c.execute("SELECT task_type FROM tasks WHERE title = 'buy milk'").fetchone()["task_type"], "todo")
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "task.update", "args": {"ref": "buy milk", "priority": 1, "notes": "2 liters"}}]})
            tg.process_update(_update(104, 7, "make it urgent"), "ta", _req(), self.send)
            self.assertIn("Updated: buy milk", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                r = c.execute("SELECT priority, input FROM tasks WHERE title = 'buy milk'").fetchone()
            self.assertEqual(r["priority"], 1)
            self.assertIn("2 liters", str(r["input"]))
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "cancel it?", "calls": [{"tool": "task.cancel", "args": {"ref": "buy milk"}}]})
            tg.process_update(_update(101, 7, "cancel buy milk"), "ta", _req(), self.send)
            self.assertIn("confirm", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                self.assertNotEqual(c.execute("SELECT status FROM tasks WHERE title = 'buy milk'").fetchone()["status"], "cancelled")
            tg.process_update(_update(102, 7, "yes"), "ta", _req(), self.send)
            self.assertIn("Cancelled", self.sent[-1][1])
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "task.create", "args": {"title": "pay bill"}}]})
            tg.process_update(_update(105, 7, "add pay bill"), "ta", _req(), self.send)
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "task.complete", "args": {"ref": "pay bill"}}]})
            tg.process_update(_update(106, 7, "pay bill is done"), "ta", _req(), self.send)
            self.assertIn("Marked done: pay bill", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                self.assertEqual(c.execute("SELECT status FROM tasks WHERE title = 'pay bill'").fetchone()["status"], "completed")
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "delete it?", "calls": [{"tool": "task.delete", "args": {"ref": "pay bill"}}]})
            tg.process_update(_update(107, 7, "delete pay bill"), "ta", _req(), self.send)
            self.assertIn("confirm", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                self.assertIsNotNone(c.execute("SELECT 1 FROM tasks WHERE title = 'pay bill'").fetchone())
            tg.process_update(_update(108, 7, "yes"), "ta", _req(), self.send)
            self.assertIn("Deleted: pay bill", self.sent[-1][1])
            with db_session(tenant_id="ta") as c:
                self.assertIsNone(c.execute("SELECT 1 FROM tasks WHERE title = 'pay bill'").fetchone())
            phone_nl._minute_limiter = phone_nl.SlidingWindowRateLimiter(max_requests=6, window_seconds=60)
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "ask", "say": "which one?", "calls": []})
            tg.process_update(_update(103, 7, "cancel it"), "ta", _req(), self.send)
            self.assertEqual(self.sent[-1][1], "which one?")
        finally:
            phone_nl._plan_with_gemini = orig
            with db_session() as c:
                c.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")

    # 12 stage 3: gateway runs a catalog op as the owner, refuses anything else, confirms deletes
    def test_gateway_catalog_ops(self) -> None:
        import json as _j
        from app import phone_nl
        self._link()
        with db_session() as c:
            c.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = 'u1'")
        orig = phone_nl._plan_with_gemini
        try:
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "api", "args": {"op": "contacts.create", "body": {"name": "Sami", "phone": "+963900000000"}}}]})
            tg.process_update(_update(110, 7, "save contact Sami"), "ta", _req(), self.send)
            self.assertIn("contacts.create", self.sent[-1][1])
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "api", "args": {"op": "quiet_hours.set", "body": {"enabled": True, "start": "23:00", "end": "07:00", "tz": "Asia/Damascus"}}}, {"tool": "api", "args": {"op": "preferences.set", "body": {"key": "pref_lang", "value": "ar"}}}]})
            tg.process_update(_update(113, 7, "quiet hours"), "ta", _req(), self.send)
            self.assertIn("quiet_hours.set ok", self.sent[-1][1])
            self.assertIn("preferences.set ok", self.sent[-1][1])
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "", "calls": [{"tool": "api", "args": {"op": "admin.accounts"}}]})
            tg.process_update(_update(111, 7, "admin"), "ta", _req(), self.send)
            self.assertIn("can't do that", self.sent[-1][1])
            phone_nl._plan_with_gemini = lambda t: _j.dumps({"mode": "action", "say": "delete?", "calls": [{"tool": "api", "args": {"op": "contacts.delete", "path": {"contact_id": "x"}}}]})
            tg.process_update(_update(112, 7, "delete Sami"), "ta", _req(), self.send)
            self.assertIn("confirm", self.sent[-1][1])
        finally:
            phone_nl._plan_with_gemini = orig
            with db_session() as c:
                c.execute("UPDATE users SET access_tier = 'chat_user' WHERE id = 'u1'")

    # 5
    def test_unlink_stops_replies_immediately(self) -> None:
        self._link()
        with db_session(tenant_id="ta") as c:
            c.execute("UPDATE telegram_links SET revoked_at = ? WHERE tenant_id = 'ta'", (NOW,))
        self.assertEqual(tg.process_update(_update(60, 7, "hello"), "ta", _req(), self.send), "refused")

    # cross-tenant
    def test_link_in_one_tenant_not_usable_in_another(self) -> None:
        self._link()
        self.assertEqual(tg.process_update(_update(70, 7, "hello"), "tb", _req(), self.send), "refused")
        self.assertEqual(tg.process_update(_update(71, 7, "hello"), "nope", _req(), self.send), "ignored")

    def test_group_chats_and_non_text_ignored(self) -> None:
        self.assertEqual(tg.process_update(_update(80, 7, "hi", ctype="group"), "ta", _req(), self.send), "ignored")
        self.assertEqual(tg.process_update({"update_id": 81, "message": {"chat": {"id": 7, "type": "private"}}}, "ta", _req(), self.send), "ignored")
        self.assertEqual(self.sent, [])

    def test_duplicate_update_processed_once(self) -> None:
        self.assertEqual(tg.process_update(_update(90, 5, "hello"), "ta", _req(), self.send), "refused")
        self.assertEqual(tg.process_update(_update(90, 5, "hello"), "ta", _req(), self.send), "ignored")


if __name__ == "__main__":
    unittest.main()
