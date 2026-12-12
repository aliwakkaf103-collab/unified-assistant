"""M7 slice 1: evaluations + approval gate, structured agent messages, supervisor scan, tenant isolation."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.agent_registry import supervisor_scan  # noqa: E402
from app.db import db_session, init_db, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

D = "/api/v1/agents/definitions"
A = "/api/v1/agents"


class TestM7(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.ea = register(cls.c, "m7a")
        cls.h = login(app, cls.ea)["h"]
        cls.h2 = login(app, register(cls.c, "m7b"))["h"]
        cls.pid = cls.req("POST", "/api/v1/projects", json={"key": "m7", "name": "M7"}).json()["data"]["id"]
        with db_session() as conn:
            p = conn.execute("SELECT tenant_id, owner_id FROM projects WHERE id = ?", (cls.pid,)).fetchone()
        cls.tid, cls.uid = str(p["tenant_id"]), str(p["owner_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    @classmethod
    def req(cls, m, path, h=None, **kw):
        return TestClient(app, raise_server_exceptions=False).request(m, path, headers=h or cls.h, **kw)

    def _def(self, policies=None) -> str:
        r = self.req("POST", D, json={"project_id": self.pid, "key": f"k-{uuid4().hex[:6]}", "name": "A", "policies": policies or {}})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _task(self, status="pending", attempts=0, max_attempts=3, deadline=None) -> str:
        tid, now = str(uuid4()), utc_now()
        with db_session(tenant_id=self.tid) as conn:
            conn.execute(
                "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, attempt_count, max_attempts, deadline_at, operation_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, self.tid, self.pid, self.uid, "t", status, attempts, max_attempts, deadline, str(uuid4()), now, now),
            )
        return tid

    def test_requires_auth(self) -> None:
        self.assertEqual(self.c.get(f"{A}/supervisor/findings").status_code, 401)
        self.assertEqual(self.c.post(f"{A}/messages", json={}).status_code, 401)

    def test_evaluation_record_list_and_isolation(self) -> None:
        d = self._def()
        r = self.req("POST", f"{D}/{d}/evaluations", json={"suite": "smoke", "score": 0.9, "passed": True, "evidence": {"cases": 12}})
        self.assertEqual(r.status_code, 201, r.text)
        items = self.req("GET", f"{D}/{d}/evaluations").json()["data"]["items"]
        self.assertEqual((len(items), items[0]["passed"], items[0]["evidence"]["cases"], items[0]["definition_version"]), (1, True, 12, 1))
        self.assertEqual(self.req("GET", f"{D}/{d}/evaluations", h=self.h2).status_code, 404)
        self.assertEqual(self.req("POST", f"{D}/{d}/evaluations", h=self.h2, json={"suite": "x", "score": 1, "passed": True}).status_code, 404)
        self.assertEqual(self.req("POST", f"{D}/{d}/evaluations", json={"suite": "x", "score": 1.5, "passed": True}).status_code, 422)

    def test_approval_gate_only_when_policy_requires_it(self) -> None:
        plain = self._def()
        self.assertEqual(self.req("POST", f"{D}/{plain}/approve", json={"version": 1}).status_code, 200)
        gated = self._def({"require_evaluation": True})
        self.assertEqual(self.req("POST", f"{D}/{gated}/approve", json={"version": 1}).status_code, 409)
        self.req("POST", f"{D}/{gated}/evaluations", json={"suite": "s", "score": 0.2, "passed": False})
        self.assertEqual(self.req("POST", f"{D}/{gated}/approve", json={"version": 1}).status_code, 409)
        self.req("POST", f"{D}/{gated}/evaluations", json={"suite": "s", "score": 0.95, "passed": True})
        self.assertEqual(self.req("POST", f"{D}/{gated}/approve", json={"version": 1}).status_code, 200)

    def test_messages_structured_and_tenant_scoped(self) -> None:
        t = self._task()
        body = {"task_id": t, "correlation_id": "corr-1", "kind": "handoff", "payload": {"to": "reviewer", "ask": "check"}}
        r = self.req("POST", f"{A}/messages", json=body)
        self.assertEqual(r.status_code, 201, r.text)
        items = self.req("GET", f"{A}/messages?task_id={t}").json()["data"]["items"]
        self.assertEqual((len(items), items[0]["correlation_id"], items[0]["payload"]["to"]), (1, "corr-1", "reviewer"))
        self.assertEqual(self.req("POST", f"{A}/messages", json={**body, "kind": "gossip"}).status_code, 400)
        self.assertEqual(self.req("POST", f"{A}/messages", json={**body, "confidence": 2}).status_code, 422)
        self.assertEqual(self.req("POST", f"{A}/messages", h=self.h2, json=body).status_code, 404)
        self.assertEqual(self.req("GET", f"{A}/messages?task_id={t}", h=self.h2).json()["data"]["items"], [])

    def test_supervisor_scan_finds_dedupes_and_resolves(self) -> None:
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        late = self._task("running", deadline=past)
        ontime = self._task("running", deadline=future)
        dead = self._task("failed", attempts=3, max_attempts=3)
        retryable = self._task("failed", attempts=1, max_attempts=3)
        unsure = self._task("running")
        self.req("POST", f"{A}/messages", json={"task_id": unsure, "correlation_id": "c", "kind": "result", "confidence": 0.2})
        confident = self._task("running")
        self.req("POST", f"{A}/messages", json={"task_id": confident, "correlation_id": "c", "kind": "result", "confidence": 0.9})
        first = self.req("POST", f"{A}/supervisor/scan").json()["data"]
        got = {(o["task_id"], o["kind"]) for o in first["opened"]}
        self.assertIn((late, "timeout"), got)
        self.assertIn((dead, "repeated_failure"), got)
        self.assertIn((unsure, "low_confidence"), got)
        for t in (ontime, retryable, confident):
            self.assertNotIn(t, {x[0] for x in got})
        self.assertEqual(self.req("POST", f"{A}/supervisor/scan").json()["data"]["count"], 0)
        findings = self.req("GET", f"{A}/supervisor/findings").json()["data"]["items"]
        fid = next(f["id"] for f in findings if f["task_id"] == late)
        self.assertEqual(self.req("GET", f"{A}/supervisor/findings", h=self.h2).json()["data"]["items"], [])
        self.assertEqual(self.req("POST", f"{A}/supervisor/findings/{fid}/resolve", h=self.h2).status_code, 404)
        self.assertEqual(self.req("POST", f"{A}/supervisor/findings/{fid}/resolve").status_code, 200)
        self.assertNotIn(fid, [f["id"] for f in self.req("GET", f"{A}/supervisor/findings").json()["data"]["items"]])
        # still failing after resolve: a new scan opens it again
        again = self.req("POST", f"{A}/supervisor/scan").json()["data"]["opened"]
        self.assertIn((late, "timeout"), {(o["task_id"], o["kind"]) for o in again})

    def test_scan_function_respects_injected_now(self) -> None:
        t = self._task("running", deadline=(datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat())
        with db_session(tenant_id=self.tid) as conn:
            self.assertNotIn(t, [o["task_id"] for o in supervisor_scan(conn, self.tid)])
            opened = supervisor_scan(conn, self.tid, now_utc=datetime.now(timezone.utc) + timedelta(hours=1))
        self.assertIn(t, [o["task_id"] for o in opened])


if __name__ == "__main__":
    unittest.main()
