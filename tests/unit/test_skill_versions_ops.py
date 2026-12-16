"""Skill foundry ops 1+2: guided draft/validate/dry-run, publish -> version N, rollback, diff."""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from worker.skill_foundry import coded_errors, diff_manifests, draft_skill, dry_run_plan  # noqa: E402
from providers.tool_gateway import ProductionToolGateway  # noqa: E402

_PW = "Strong-Versions-Password-2026!"


class TestPureHelpers(unittest.TestCase):
    def test_coded_errors_map_to_stable_codes(self):
        m = draft_skill("x", "y")["manifest"]
        m["permissions"] = ["root"]
        m["allowed_tools"] = ["nope"]
        m["timeout"] = 999
        m["execution_policy"]["allow_host_fs"] = True
        del m["outputs"]
        errs = coded_errors(__import__("worker.skill_sandbox", fromlist=["x"]).validate_skill_manifest(m))
        by = {e["code"]: e for e in errs}
        self.assertEqual(set(by), {"MISSING_KEYS", "FORBIDDEN_PERMISSIONS", "UNKNOWN_TOOLS", "BAD_TIMEOUT", "HOST_FS"})
        self.assertEqual(by["MISSING_KEYS"]["items"], ["outputs"])
        self.assertEqual(by["FORBIDDEN_PERMISSIONS"]["items"], ["root"])
        self.assertEqual(by["UNKNOWN_TOOLS"]["items"], ["nope"])
        self.assertEqual(by["HOST_FS"]["field"], "execution_policy.allow_host_fs")
        self.assertEqual(coded_errors(["something new"])[0]["code"], "UNKNOWN")

    def test_diff_manifests(self):
        a = {"a": 1, "b": {"c": [1], "d": 2}, "gone": True}
        b = {"a": 1, "b": {"c": [1, 2], "d": 2}, "new": "x"}
        rows = {r["path"]: r["change"] for r in diff_manifests(a, b)}
        self.assertEqual(rows, {"b.c": "changed", "gone": "removed", "new": "added"})
        self.assertEqual(diff_manifests(a, copy.deepcopy(a)), [])

    def test_dry_run_plan_never_executes_and_flags_blocked(self):
        tools = ProductionToolGateway().list_tools()
        m = draft_skill("x", "y", wanted_tools=["calculator"])["manifest"]
        plan = dry_run_plan(m, {"query": "hi"}, tools, adapter_ready=False)
        self.assertTrue(plan["ok"])
        self.assertFalse(plan["executed"])
        self.assertEqual(plan["steps"][0]["status"], "ok")
        side = next(t["name"] for t in tools if t.get("side_effect") is not False)
        m2 = copy.deepcopy(m)
        m2["allowed_tools"] = [side]
        p2 = dry_run_plan(m2, {}, tools, adapter_ready=True)
        self.assertFalse(p2["ok"])
        self.assertEqual(p2["steps"][0]["status"], "side_effect_blocked")
        m3 = copy.deepcopy(m)
        m3["execution_policy"]["steps"] = [{"tool": "calculator", "payload": {}}, {"tool": "ghost"}]
        p3 = dry_run_plan(m3, {}, tools, adapter_ready=True)
        self.assertEqual([s["status"] for s in p3["steps"]], ["ok", "unknown_tool"])
        p4 = dry_run_plan(m, {"target_url": "https://evil.example/x"}, tools, adapter_ready=True)
        self.assertFalse(p4["egress"]["allowed"])
        self.assertFalse(p4["ok"])


class TestVersionsApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.h = cls._register("ver1")
        cls.h2 = cls._register("ver2")

    @classmethod
    def _register(cls, slug):
        email = f"{slug}@example.test"
        r = cls.client.post("/api/v1/auth/register", json={"email": email, "password": _PW, "display_name": slug, "tenant_name": slug, "tenant_slug": f"{slug}-ws"})
        assert r.status_code == 201, r.text
        l = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        assert l.status_code == 200, l.text
        return {"Authorization": f"Bearer {l.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _create(self, name, manifest=None):
        d = self.client.post("/api/v1/skills/draft", json={"name": name, "description": "d", "wanted_tools": ["calculator"]}, headers=self.h).json()["data"]
        body = {"name": d["name"], "checksum": d["checksum"], "manifest": manifest or d["manifest"], "description": "d"}
        r = self.client.post("/api/v1/skills", json=body, headers=self.h)
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()["data"]["id"]

    def _publish(self, sid):
        t = self.client.post(f"/api/v1/skills/{sid}/test", headers=self.h)
        self.assertEqual(t.status_code, 200, t.text)
        p = self.client.post(f"/api/v1/skills/{sid}/publish", headers=self.h)
        self.assertEqual(p.status_code, 200, p.text)
        return p.json()["data"]

    def test_guided_draft_validate_and_coded_errors(self):
        r = self.client.post("/api/v1/skills/draft", json={"name": "Weekly Summary", "description": "x", "wanted_tools": ["calculator", "shell"]}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(d["name"], "weekly-summary")
        self.assertEqual(d["dropped_tools"], ["shell"])
        self.assertEqual(d["validation_errors"], [])
        self.assertEqual(len(d["checksum"]), 64)
        bad = copy.deepcopy(d["manifest"])
        bad["permissions"] = ["root"]
        v = self.client.post("/api/v1/skills/validate", json={"manifest": bad}, headers=self.h).json()["data"]
        self.assertFalse(v["valid"])
        self.assertEqual(v["errors"][0]["code"], "FORBIDDEN_PERMISSIONS")
        # create still rejects it and now carries the coded list
        c = self.client.post("/api/v1/skills", json={"name": "bad-one", "checksum": "abcdefgh1", "manifest": bad}, headers=self.h)
        self.assertEqual(c.status_code, 400)
        self.assertEqual(c.json()["error"]["details"]["errors"][0]["code"], "FORBIDDEN_PERMISSIONS")
        self.assertEqual(self.client.post("/api/v1/skills/draft", json={"name": "x"}, headers=self.h).status_code, 422)

    def test_dry_run_persists_nothing(self):
        sid = self._create("dry-one")
        r = self.client.post(f"/api/v1/skills/{sid}/dry-run", json={"inputs": {"query": "q"}}, headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertTrue(d["dry_run"] and not d["executed"] and d["ok"])
        self.assertEqual(d["approval_status"], "draft")
        runs = self.client.get(f"/api/v1/skills/{sid}/runs", headers=self.h).json()["data"]["items"]
        self.assertEqual(runs, [])
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/dry-run", json={}, headers=self.h2).status_code, 404)

    def test_publish_creates_versions_edit_resets_rollback_and_diff(self):
        sid = self._create("ver-flow")
        self.assertEqual(self.client.get(f"/api/v1/skills/{sid}/history", headers=self.h).json()["data"]["items"], [])
        self.assertEqual(self._publish(sid)["version_no"], 1)
        # edit resets approval (existing behaviour) and must be republished as v2
        m2 = self.client.get(f"/api/v1/skills/{sid}", headers=self.h).json()["data"]["manifest"]
        import json as _j
        m2 = _j.loads(m2) if isinstance(m2, str) else m2
        m2["timeout"] = 45
        pr = self.client.patch(f"/api/v1/skills/{sid}", json={"manifest": m2, "description": "v2 desc"}, headers=self.h)
        self.assertEqual(pr.json()["data"]["approval_status"], "draft")
        d_draft = self.client.get(f"/api/v1/skills/{sid}/diff?from=1&to=draft", headers=self.h).json()["data"]
        self.assertEqual([c["path"] for c in d_draft["changes"]], ["description", "timeout"])
        self.assertEqual(self._publish(sid)["version_no"], 2)
        hist = self.client.get(f"/api/v1/skills/{sid}/history", headers=self.h).json()["data"]
        self.assertEqual([i["version_no"] for i in hist["items"]], [2, 1])
        self.assertEqual(hist["current"], 2)
        df = self.client.get(f"/api/v1/skills/{sid}/diff", headers=self.h).json()["data"]
        self.assertEqual((df["from"], df["to"]), ("1", "2"))
        tc = next(c for c in df["changes"] if c["path"] == "timeout")
        self.assertEqual((tc["before"], tc["after"]), (30, 45))
        rb = self.client.post(f"/api/v1/skills/{sid}/rollback", json={}, headers=self.h)
        self.assertEqual(rb.status_code, 200, rb.text)
        self.assertEqual(rb.json()["data"]["restored_version"], 1)
        self.assertEqual(rb.json()["data"]["version_no"], 3)
        cur = self.client.get(f"/api/v1/skills/{sid}", headers=self.h).json()["data"]
        mc = _j.loads(cur["manifest"]) if isinstance(cur["manifest"], str) else cur["manifest"]
        self.assertEqual(mc["timeout"], 30)
        self.assertEqual(cur["approval_status"], "published")
        self.assertEqual(cur["description"], "d")
        self.assertEqual(self.client.get(f"/api/v1/skills/{sid}/diff?from=1&to=3", headers=self.h).json()["data"]["identical"], True)

    def test_rollback_guards_and_isolation(self):
        sid = self._create("ver-guard")
        r = self.client.post(f"/api/v1/skills/{sid}/rollback", json={}, headers=self.h)
        self.assertEqual(r.status_code, 409)
        self._publish(sid)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={}, headers=self.h).status_code, 409)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 9}, headers=self.h).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 0}, headers=self.h).status_code, 422)
        for path in ("history", "diff?from=1&to=1"):
            self.assertEqual(self.client.get(f"/api/v1/skills/{sid}/{path}", headers=self.h2).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 1}, headers=self.h2).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/skills/{sid}/diff?from=x&to=1", headers=self.h).status_code, 400)
        self.client.delete(f"/api/v1/skills/{sid}", headers=self.h)
        self.assertEqual(self.client.post(f"/api/v1/skills/{sid}/rollback", json={"to_version": 1}, headers=self.h).status_code, 409)


if __name__ == "__main__":
    unittest.main()
