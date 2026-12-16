"""M1 op 11: cancel-plan (atomic, idempotent) and the first-run approval gate."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent_definition_instance_lifecycle_b6 import ApiCase, db_session  # noqa: E402

PROMPT = "Research the top three project management tools and summarize pricing"


class TestPlanGate(ApiCase):
    SLUGS = ("pgalpha", "pgbeta")

    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        r = cls.req(cls, "POST", "/api/v1/projects", json={"key": "pgproj", "name": "PG"})
        assert r.status_code == 201, r.text
        cls.project_id = r.json()["data"]["id"]
        cls.tenant_id = cls.req(cls, "GET", "/api/v1/me").json()["data"]["active_tenant_id"]

    def _plan(self, **kw):
        return self.req("POST", "/api/v1/tasks/plan", json={"project_id": self.project_id, "prompt": PROMPT, "create_subtasks": True, **kw})

    def _status(self, tid: str) -> str:
        with db_session(tenant_id=self.tenant_id) as conn:
            return conn.execute("SELECT status FROM tasks WHERE id = ?", (tid,)).fetchone()["status"]

    def _set(self, tid: str, status: str, locked: bool = False) -> None:
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tasks SET status = ?, locked_by = ? WHERE id = ?", (status, "w1" if locked else None, tid))

    def _audit_count(self, action: str) -> int:
        with db_session(tenant_id=self.tenant_id) as conn:
            return conn.execute("SELECT COUNT(*) AS c FROM audit_events WHERE action = ?", (action,)).fetchone()["c"]

    def _made(self, **kw):
        r = self._plan(**kw)
        self.assertEqual(r.status_code, 200, r.text)
        t = r.json()["data"]["task"]
        return t["id"], [s["id"] for s in t["subtasks"]], t

    # ---- cancel-plan
    def test_cancel_plan_cancels_non_terminal_only_and_is_idempotent(self) -> None:
        pid, kids, _ = self._made()
        self.assertGreaterEqual(len(kids), 2)
        self._set(kids[0], "completed")
        self._set(kids[1], "running", locked=True)
        r = self.req("POST", f"/api/v1/tasks/{pid}/cancel-plan")
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(d["cancelled_count"], len(kids) - 1)
        self.assertNotIn(kids[0], d["cancelled_ids"])
        self.assertEqual(self._status(kids[0]), "completed")
        for k in kids[1:]:
            self.assertEqual(self._status(k), "cancelled")
        self.assertEqual(self._status(pid), "cancelled")
        with db_session(tenant_id=self.tenant_id) as conn:
            row = conn.execute("SELECT locked_by, cancel_requested_at FROM tasks WHERE id = ?", (kids[1],)).fetchone()
        self.assertIsNone(row["locked_by"])
        self.assertIsNotNone(row["cancel_requested_at"])
        before = self._audit_count("plan.cancelled")
        again = self.req("POST", f"/api/v1/tasks/{pid}/cancel-plan")
        self.assertEqual(again.status_code, 200, again.text)
        self.assertEqual(again.json()["data"]["cancelled_count"], 0)
        self.assertEqual(self._audit_count("plan.cancelled"), before)

    def test_cancelled_child_cannot_run_and_no_handoff_into_it(self) -> None:
        pid, kids, _ = self._made()
        self.req("POST", f"/api/v1/tasks/{pid}/cancel-plan")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{kids[0]}/run").status_code, 409)
        self._set(kids[1], "completed")  # simulate a finished sibling result
        r = self.req("POST", f"/api/v1/tasks/{kids[0]}/handoff", json={"from_task_id": kids[1]})
        self.assertEqual(r.status_code, 409, r.text)

    def test_cancel_plan_tenant_and_validation(self) -> None:
        pid, kids, _ = self._made()
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/cancel-plan", hdrs=self.hdrs[1]).status_code, 404)
        self.assertEqual(self.req("POST", "/api/v1/tasks/not-a-uuid/cancel-plan").status_code, 400)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{kids[0]}/cancel-plan").status_code, 409)  # a child, not a plan
        self.assertEqual(self._status(kids[0]), "pending")

    # ---- gate
    def test_gated_plan_blocks_run_until_approved(self) -> None:
        pid, kids, t = self._made(require_approval=True)
        self.assertEqual(t["status"], "pending_approval")
        self.assertEqual(self._status(pid), "pending_approval")
        first = [s["id"] for s in t["subtasks"] if s["status"] == "pending"][0]
        r = self.req("POST", f"/api/v1/tasks/{first}/run")
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(r.json()["error"]["code"], "PLAN_APPROVAL_REQUIRED")
        self.assertEqual(self._status(first), "pending")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/approve-plan", hdrs=self.hdrs[1]).status_code, 404)
        ok = self.req("POST", f"/api/v1/tasks/{pid}/approve-plan")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(self._status(pid), "blocked")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{first}/run").status_code, 202)
        self.assertEqual(self._status(first), "queued")
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/approve-plan").status_code, 409)  # already decided
        self.assertGreaterEqual(self._audit_count("plan.approved"), 1)

    def test_reject_cancels_plan(self) -> None:
        pid, kids, _ = self._made(require_approval=True)
        r = self.req("POST", f"/api/v1/tasks/{pid}/reject-plan", json={"reason": "no"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["cancelled_count"], len(kids))
        self.assertEqual({self._status(k) for k in kids} | {self._status(pid)}, {"cancelled"})
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/approve-plan").status_code, 409)
        self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/reject-plan").status_code, 409)
        self.assertGreaterEqual(self._audit_count("plan.rejected"), 1)

    def test_cancel_while_pending_approval(self) -> None:
        pid, kids, _ = self._made(require_approval=True)
        d = self.req("POST", f"/api/v1/tasks/{pid}/cancel-plan").json()["data"]
        self.assertEqual(d["cancelled_count"], len(kids))
        self.assertEqual(self._status(pid), "cancelled")

    def test_require_approval_needs_subtasks(self) -> None:
        r = self.req("POST", "/api/v1/tasks/plan", json={"project_id": self.project_id, "prompt": PROMPT, "require_approval": True})
        self.assertEqual(r.status_code, 422, r.text)

    def test_member_cannot_approve(self) -> None:
        from app.helpers import utc_now  # noqa: F401
        with db_session(tenant_id=self.tenant_id) as conn:
            conn.execute("UPDATE tenant_memberships SET role = 'member' WHERE tenant_id = ?", (self.tenant_id,))
        try:
            pid, _, _ = self._made(require_approval=True)
            self.assertEqual(self.req("POST", f"/api/v1/tasks/{pid}/approve-plan").status_code, 403)
        finally:
            with db_session(tenant_id=self.tenant_id) as conn:
                conn.execute("UPDATE tenant_memberships SET role = 'owner' WHERE tenant_id = ?", (self.tenant_id,))

    def test_worker_skips_gated_children(self) -> None:
        from worker.main import _claim_task_ids

        pid, kids, _ = self._made(require_approval=True)
        with db_session(tenant_id=self.tenant_id) as conn:
            got = {str(r["id"]) for r in _claim_task_ids(conn, self.tenant_id, "wtest", limit=500)}
        self.assertFalse(got & set(kids), got)
        self.req("POST", f"/api/v1/tasks/{pid}/approve-plan")
        with db_session(tenant_id=self.tenant_id) as conn:
            got = {str(r["id"]) for r in _claim_task_ids(conn, self.tenant_id, "wtest", limit=500)}
        self.assertTrue(got & set(kids))


if __name__ == "__main__":
    unittest.main()
