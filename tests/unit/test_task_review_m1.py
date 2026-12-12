"""Op 10: reviewer step. Score/verdict, one bounded retry, review_failed, isolation, audit, free-LLM-only."""
from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_task_tree_handoff_m1 import ApiCase  # noqa: E402

from app.db import db_session  # noqa: E402
from app.services import task_review as tr  # noqa: E402


class _FakeGemini:
    provider_name = "gemini"

    def __init__(self, content):
        self.content, self.calls = content, 0

    def generate(self, *, messages, model, tools=None, json_mode=False, timeout_seconds=30.0):
        from providers.llm import LLMResponse

        self.calls += 1
        return LLMResponse(content=self.content, provider="gemini", model=model, tokens_in=1, tokens_out=1, latency_ms=1)


class _Router:
    def __init__(self, providers):
        self.providers = providers

    def generate_with_fallback(self, **kw):
        prov = next(iter(self.providers.values()))
        resp = prov.generate(messages=kw["messages"], model="m")
        return resp, None, "r"


class TestPure(unittest.TestCase):
    def test_heuristic(self):
        self.assertEqual(tr.heuristic_review("write summary", "")[0], 0)
        self.assertEqual(tr.heuristic_review("write summary", "{}")[0], 0)
        good, _ = tr.heuristic_review("market summary report", "This market summary report covers pricing and demand in detail across regions.")
        self.assertGreaterEqual(good, tr.PASS_THRESHOLD)
        bad, _ = tr.heuristic_review("market summary", "Traceback: error: boom")
        self.assertLess(bad, tr.PASS_THRESHOLD)

    def test_decide_is_bounded(self):
        self.assertEqual(tr.decide(0, "fail", True), ("retry_queued", True))
        self.assertEqual(tr.decide(1, "fail", True), ("review_failed", False))
        self.assertEqual(tr.decide(0, "fail", False), ("review_failed", False))
        self.assertEqual(tr.decide(0, "pass", True), ("passed", False))

    def test_parse_llm(self):
        self.assertEqual(tr._parse_llm('x {"score": 140, "reasons": ["a"]} y'), (100, ["a"]))
        self.assertIsNone(tr._parse_llm("no json"))
        self.assertIsNone(tr._parse_llm('{"score": "n/a"}'))


class TestReviewApi(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "rev", "name": "R"})
        cls.project_id = r.json()["data"]["id"]
        cls._orig = tr._get_router

    @classmethod
    def tearDownClass(cls) -> None:
        tr._get_router = cls._orig
        super().tearDownClass()

    def _tenant(self) -> str:
        return self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _plan(self):
        pid = self.req("POST", "/api/v1/tasks", json={"project_id": self.project_id, "title": "plan", "budget_max_usd": 5}).json()["data"]["id"]
        kids = [self.req("POST", f"/api/v1/tasks/{pid}/children", json={"title": f"market summary {i}", "budget_max_usd": 0.5}).json()["data"]["id"] for i in range(2)]
        return pid, kids

    def _set(self, tid: str, status: str, result) -> None:
        with db_session(tenant_id=self._tenant()) as conn:
            conn.execute("UPDATE tasks SET status = ?, result = ? WHERE id = ?", (status, result, tid))

    def _status(self, tid: str) -> str:
        with db_session(tenant_id=self._tenant()) as conn:
            return conn.execute("SELECT status FROM tasks WHERE id = ?", (tid,)).fetchone()["status"]

    def _audit(self, action: str, tid: str) -> list[dict]:
        with db_session(tenant_id=self._tenant()) as conn:
            return [dict(r) for r in conn.execute("SELECT actor_type, metadata FROM audit_events WHERE action = ? AND resource_id = ?", (action, tid)).fetchall()]

    def test_pass_with_llm_one_call(self) -> None:
        gem = _FakeGemini('{"score": 88, "reasons": ["covers the goal"]}')
        tr._get_router = lambda: _Router({"gemini": gem, "openai": object()})
        pid, kids = self._plan()
        self._set(kids[0], "completed", "A market summary with figures and sources.")
        r = self.req("POST", f"/api/v1/tasks/{kids[0]}/review")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual((d["score"], d["verdict"], d["heuristic"], d["final_state"], d["retried"]), (88, "pass", False, "passed", False))
        self.assertEqual(gem.calls, 1)
        self.assertEqual(self._status(kids[0]), "completed")
        self.assertEqual(len(self._audit("task.reviewed", kids[0])), 1)
        self.assertEqual(self._audit("task.reviewed", kids[0])[0]["actor_type"], "user")

    def test_not_free_or_broken_llm_falls_back_to_heuristic(self) -> None:
        tr._get_router = lambda: _Router({"openai": object()})
        pid, kids = self._plan()
        self._set(kids[0], "completed", "The market summary 0 covers pricing, demand and regional details at length.")
        d = self.req("POST", f"/api/v1/tasks/{kids[0]}/review").json()["data"]
        self.assertTrue(d["heuristic"])
        self.assertEqual(d["verdict"], "pass")
        gem = _FakeGemini("not json at all")
        tr._get_router = lambda: _Router({"gemini": gem})
        self._set(kids[1], "completed", "The market summary 1 covers pricing, demand and regional details at length.")
        d = self.req("POST", f"/api/v1/tasks/{kids[1]}/review").json()["data"]
        self.assertTrue(d["heuristic"])
        self.assertEqual(gem.calls, 1)

    def test_fail_retries_once_then_review_failed(self) -> None:
        gem = _FakeGemini('{"score": 10}')
        tr._get_router = lambda: _Router({"gemini": gem})
        pid, kids = self._plan()
        parent_before = self.req("GET", f"/api/v1/tasks/{pid}").json()["data"]
        c = kids[0]
        self._set(c, "completed", "")  # empty result: reviewable, scores 0, no model call
        d = self.req("POST", f"/api/v1/tasks/{c}/review").json()["data"]
        self.assertEqual((d["score"], d["verdict"], d["retried"], d["retry_count"], d["final_state"]), (0, "fail", True, 1, "retry_queued"))
        self.assertEqual(self._status(c), "pending")
        self.assertEqual(gem.calls, 0)
        t = self._audit("task.retried", c)
        self.assertEqual([x["actor_type"] for x in t], ["system"])
        # pending child has no result: 409, nothing else happens
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{c}/review").status_code, 409)
        # the retry ran and failed again
        self._set(c, "completed", "")
        d = self.req("POST", f"/api/v1/tasks/{c}/review").json()["data"]
        self.assertEqual((d["verdict"], d["retried"], d["retry_count"], d["final_state"]), ("fail", False, 1, "review_failed"))
        self.assertEqual(self._status(c), "completed")
        r = self.req("POST", f"/api/v1/tasks/{c}/review")
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "REVIEW_EXHAUSTED"))
        self.assertEqual(len(self._audit("task.retried", c)), 1)
        self.assertEqual(len(self._audit("task.reviewed", c)), 2)
        hist = self.req("GET", f"/api/v1/tasks/{c}/reviews").json()["data"]
        self.assertEqual([i["final_state"] for i in hist["items"]], ["retry_queued", "review_failed"])
        # sibling and parent unaffected
        self.assertEqual(self._status(kids[1]), "pending")
        parent_after = self.req("GET", f"/api/v1/tasks/{pid}").json()["data"]
        self.assertEqual((parent_before["status"], parent_before.get("result")), (parent_after["status"], parent_after.get("result")))

    def test_guards_and_isolation(self) -> None:
        tr._get_router = lambda: _Router({"gemini": _FakeGemini('{"score": 90}')})
        pid, kids = self._plan()
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/review").status_code, 409)  # not a child
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{kids[0]}/review").status_code, 409)  # no result yet
        self._set(kids[0], "completed", "ok result text for the market summary")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{kids[0]}/review", hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self.req("GET", f"/api/v1/tasks/{kids[0]}/reviews", hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self.req("POST", "/api/v1/tasks/not-a-uuid/review").status_code, 400)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{kids[0]}/review").status_code, 200)


class TestMigration(unittest.TestCase):
    def test_migration_shape(self) -> None:
        root = Path(__file__).resolve().parents[2]
        t = (root / "migrations/versions/0029_task_reviews.py").read_text()
        self.assertIn('down_revision = "0028_document_tags"', t)
        self.assertIn("FORCE ROW LEVEL SECURITY", t)
        self.assertIn("GRANT SELECT, INSERT ON task_reviews", t)
        self.assertNotIn("UPDATE", re.findall(r"GRANT [^;]*", t)[0])
        self.assertIn("task_reviews", (root / "apps/api/app/db.py").read_text())


if __name__ == "__main__":
    unittest.main()
