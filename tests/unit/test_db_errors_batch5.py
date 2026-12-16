from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import httpx  # noqa: E402
import psycopg  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from psycopg import errors as pgerr  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from app.db_errors import register_db_error_handlers  # noqa: E402

RAISERS = {
    "unique": pgerr.UniqueViolation("duplicate key value violates unique constraint secret_idx DETAIL Key (email)=(a@b.c)"),
    "fk": pgerr.ForeignKeyViolation("fk"),
    "check": pgerr.CheckViolation("check"),
    "notnull": pgerr.NotNullViolation("nn"),
    "badtext": pgerr.InvalidTextRepresentation('invalid input syntax for type uuid: "x"'),
    "toolong": pgerr.StringDataRightTruncation("too long"),
    "numrange": pgerr.NumericValueOutOfRange("range"),
    "timeout": httpx.ReadTimeout("slow"),
    "upstream": httpx.HTTPStatusError("boom https://k.example/?key=SECRET", request=httpx.Request("POST", "https://x"), response=httpx.Response(500)),
    "sqlite_unique": sqlite3.IntegrityError("UNIQUE constraint failed: users.email"),
    "sqlite_fk": sqlite3.IntegrityError("FOREIGN KEY constraint failed"),
    "sqlite_other": sqlite3.IntegrityError("NOT NULL constraint failed: t.c"),
}


def _client() -> TestClient:
    app = FastAPI()
    register_db_error_handlers(app)

    @app.get("/boom/{name}")
    def boom(name: str) -> None:
        raise RAISERS[name]

    return TestClient(app, raise_server_exceptions=False)


class TestDbErrors(unittest.TestCase):
    def _check(self, name: str, status: int, code: str) -> dict:
        r = _client().get(f"/boom/{name}")
        self.assertEqual(r.status_code, status, name)
        body = r.json()
        self.assertEqual(body["error"]["code"], code)
        self.assertNotIn("SECRET", r.text)
        self.assertNotIn("secret_idx", r.text)
        self.assertNotIn("a@b.c", r.text)
        return body

    def test_unique_violation_is_409(self) -> None:
        self._check("unique", 409, "CONFLICT")

    def test_foreign_key_is_409(self) -> None:
        self._check("fk", 409, "CONFLICT")

    def test_check_violation_is_422(self) -> None:
        self._check("check", 422, "VALIDATION_ERROR")

    def test_not_null_is_422(self) -> None:
        self._check("notnull", 422, "VALIDATION_ERROR")

    def test_invalid_text_representation_is_422(self) -> None:
        self._check("badtext", 422, "VALIDATION_ERROR")

    def test_data_errors_are_422(self) -> None:
        self._check("toolong", 422, "VALIDATION_ERROR")
        self._check("numrange", 422, "VALIDATION_ERROR")

    def test_upstream_status_error_is_502_without_leak(self) -> None:
        self._check("upstream", 502, "UPSTREAM_ERROR")

    def test_upstream_timeout_is_504(self) -> None:
        self._check("timeout", 504, "UPSTREAM_TIMEOUT")

    def test_sqlite_integrity_parity(self) -> None:
        self._check("sqlite_unique", 409, "CONFLICT")
        self._check("sqlite_fk", 409, "CONFLICT")
        self._check("sqlite_other", 422, "VALIDATION_ERROR")

    def test_registered_on_main_app(self) -> None:
        from app.main import app

        self.assertIn(psycopg.errors.UniqueViolation, app.exception_handlers)
        self.assertIn(httpx.HTTPStatusError, app.exception_handlers)


if __name__ == "__main__":
    unittest.main()


class TestChatToolHardening(unittest.TestCase):
    def test_parse_priority(self) -> None:
        from app.chat_actions import parse_priority as pp

        self.assertEqual([pp(2), pp("2"), pp(2.9), pp("high"), pp("URGENT"), pp("عاجل"), pp("P1"), pp(99), pp(-3)], [2, 2, 2, 2, 1, 1, 1, 5, 1])
        self.assertEqual([pp("whatever"), pp(None), pp(True), pp([1])], [3, 3, 3, 3])
        self.assertEqual(pp("junk", 4), 4)

    def test_parse_limit(self) -> None:
        from app.chat_actions import parse_limit as pl

        self.assertEqual([pl("5", 8, 15), pl(500, 8, 15), pl(0, 8, 15), pl("many", 8, 15), pl(None, 8, 15), pl(float("inf"), 8, 15)], [5, 15, 1, 8, 8, 8])

    def test_clean_text(self) -> None:
        from app.chat_actions import clean_text as ct

        self.assertEqual(ct(["a", "b"], 50), "a, b")
        self.assertEqual((ct(None, 5), ct({"x": 1}, 5), ct(12345, 3), ct("  hi ", 10)), ("", "", "123", "hi"))

    def test_like_escape(self) -> None:
        from app.chat_actions import like_escape as le

        self.assertEqual(le("50%_off\\"), "50\\%\\_off\\\\")

    def test_friendly_error(self) -> None:
        from app.chat_actions import friendly_error as fe

        self.assertIn("already exists", fe(pgerr.UniqueViolation("x")))
        self.assertIn("already exists", fe(sqlite3.IntegrityError("x")))
        self.assertIn("wrong type", fe(TypeError("x")))
        self.assertEqual(fe(KeyError("k")), "failed (KeyError)")
        from pydantic import BaseModel, Field, ValidationError

        class M(BaseModel):
            title: str = Field(min_length=1)

        try:
            M(title="")
        except ValidationError as e:
            self.assertIn("invalid title", fe(e))


class TestTelegramSend(unittest.TestCase):
    def _run(self, seq):
        import io
        import urllib.error
        from unittest import mock

        from app import telegram_channel as tg

        calls = []

        def fake(req, timeout=0):
            calls.append(1)
            r = seq[min(len(calls) - 1, len(seq) - 1)]
            if isinstance(r, int):
                raise urllib.error.HTTPError("u", r, "x", {}, io.BytesIO(b'{"parameters": {"retry_after": 2}}'))
            return io.BytesIO(b'{"ok":true,"result":{"message_id":1}}')

        waits = []
        with mock.patch("urllib.request.urlopen", fake):
            ok = tg._send_part("T", "1", "hi", sleep=waits.append)
        return ok, len(calls), waits

    def test_ok_first_try(self) -> None:
        from app.telegram_channel import TelegramDelivery as D
        self.assertEqual(self._run(["ok"]), (D.DELIVERED, 1, []))

    def test_429_waits_retry_after_then_succeeds(self) -> None:
        from app.telegram_channel import TelegramDelivery as D
        self.assertEqual(self._run([429, "ok"]), (D.DELIVERED, 2, [2.0]))
        self.assertEqual(self._run([429, 429]), (D.REJECTED, 2, [2.0]))

    def test_5xx_is_uncertain_and_not_retried(self) -> None:
        from app.telegram_channel import TelegramDelivery as D
        self.assertEqual(self._run([502, "ok"]), (D.UNCERTAIN, 1, []))

    def test_4xx_not_retried(self) -> None:
        from app.telegram_channel import TelegramDelivery as D
        self.assertEqual(self._run([400, "ok"]), (D.REJECTED, 1, []))


class TestAuditNormalization(unittest.TestCase):
    def test_outcome_is_always_an_allowed_value(self) -> None:
        from app.helpers import normalize_audit_outcome as n

        self.assertEqual([n("success"), n("denied"), n("failed")], ["success", "denied", "failed"])
        self.assertEqual([n("failure"), n("ERROR"), n("ok"), n("blocked"), n(None), n("weird")], ["failed", "failed", "success", "denied", "failed", "failed"])

    def test_chat_audit_outcome_matches_the_db_check(self) -> None:
        from app import brain

        self.assertIn(brain.outcome_of(["x: 404 nope"]), ("success", "denied", "failed"))

    def test_record_audit_event_survives_bad_ids_and_outcomes(self) -> None:
        import json as _j
        import os
        import tempfile

        os.environ.setdefault("DATABASE_URL", "sqlite:///" + tempfile.mkdtemp() + "/a.db")
        from app.db import db_session, init_db
        from app.helpers import record_audit_event

        init_db()
        with db_session() as c:
            c.execute("INSERT INTO tenants (id, slug, name, created_at, updated_at) VALUES ('tau', 'tau', 'tau', '2000-01-01T00:00:00Z', '2000-01-01T00:00:00Z')")
        with db_session(tenant_id="tau") as c:
            eid = record_audit_event(c, tenant_id="tau", actor_type="user", actor_id="null", action="t.x", resource_type="t", resource_id="not-a-uuid", outcome="failure")
            row = c.execute("SELECT actor_id, outcome, metadata FROM audit_events WHERE id = ?", (eid,)).fetchone()
        self.assertIsNone(row["actor_id"])
        self.assertEqual(row["outcome"], "failed")
        md = _j.loads(row["metadata"]) if isinstance(row["metadata"], str) else row["metadata"]
        self.assertEqual((md["actor_ref"], md["resource_ref"]), ("null", "not-a-uuid"))
