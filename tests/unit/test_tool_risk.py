"""Per-tool risk classes (0-3): classification, approval-list preview enrichment, and
SOC propose-response deriving risk_level from the class instead of a hardcoded value."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from app.tool_risk import RISK_LEVEL_FOR_CLASS, preview_for, risk_for  # noqa: E402


class TestRiskClassification(unittest.TestCase):
    def test_soc_actions_individually_classified(self) -> None:
        self.assertEqual(risk_for("soc.preserve_evidence").cls, 1)
        self.assertEqual(risk_for("soc.rotate_secret").cls, 2)
        self.assertEqual(risk_for("soc.revoke_sessions").cls, 3)
        self.assertEqual(risk_for("soc.disable_account").cls, 3)
        self.assertEqual(risk_for("soc.isolate_device").cls, 3)

    def test_risk_level_mapping(self) -> None:
        self.assertEqual(RISK_LEVEL_FOR_CLASS, {0: "low", 1: "medium", 2: "high", 3: "critical"})

    def test_read_only_tools(self) -> None:
        for t in ("weather.now", "fx.rate", "wiki.summary", "math.calc", "knowledge.search", "task.list", "approvals.list", "soc.incidents"):
            self.assertEqual(risk_for(t).cls, 0, t)
            self.assertTrue(risk_for(t).reversible, t)
            self.assertFalse(risk_for(t).externally_visible, t)

    def test_internal_and_destructive(self) -> None:
        self.assertEqual(risk_for("task.create").cls, 1)
        self.assertEqual(risk_for("memory.add").cls, 1)
        self.assertEqual(risk_for("task.delete").cls, 3)
        self.assertEqual(risk_for("memory.delete").cls, 3)
        self.assertEqual(risk_for("contacts.delete").cls, 3)
        self.assertFalse(risk_for("task.delete").reversible)

    def test_prefix_fallback_soc_unknown_is_containment(self) -> None:
        r = risk_for("soc.some_future_action")
        self.assertEqual(r.cls, 3)
        self.assertFalse(r.unclassified)

    def test_unknown_defaults_to_class_2_never_0(self) -> None:
        for t in ("", None, "totally.unknown.tool", "send_message"):
            r = risk_for(t)
            self.assertEqual(r.cls, 2, t)
            self.assertTrue(r.unclassified, t)
            self.assertIn("unclassified", r.label)

    def test_preview_shape_and_languages(self) -> None:
        p = preview_for("soc.revoke_sessions")
        self.assertEqual(set(p), {"class", "label", "risk_level", "reversible", "externally_visible", "consequence", "consequence_ar"})
        self.assertEqual(p["class"], 3)
        self.assertEqual(p["risk_level"], "critical")
        self.assertTrue(p["consequence"])
        self.assertTrue(p["consequence_ar"])
        self.assertNotEqual(p["consequence"], p["consequence_ar"])

    def test_never_raises_on_garbage(self) -> None:
        self.assertEqual(risk_for(123).cls, 2)
        self.assertEqual(preview_for({"x": 1})["class"], 2)


from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_after, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Chat-Password-2026!"


class TestRiskDrivenApprovals(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        email = "toolrisk@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "TR", "tenant_name": "TR WS", "tenant_slug": "toolrisk-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        with db_session() as conn:
            cls.tenant_id = conn.execute("SELECT id FROM tenants WHERE slug = 'toolrisk-ws'").fetchone()["id"]
        with db_session(tenant_id=cls.tenant_id) as conn:
            owner = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()["id"]
            cls.asset_id = str(uuid4())
            conn.execute(
                """
                INSERT INTO authorized_assets (id, tenant_id, asset_type, identifier, display_name, owner_id, authorization_proof, scope_notes, status, authorized_until, created_at, updated_at)
                VALUES (?, ?, 'server', 'asset-tr', 'asset', ?, 'proof', '', 'active', ?, ?, ?)
                """,
                (cls.asset_id, cls.tenant_id, owner, utc_after(hours=24 * 365), utc_now(), utc_now()),
            )
            cls.incident_id = str(uuid4())
            conn.execute(
                "INSERT INTO security_incidents (id, tenant_id, asset_id, title, severity, status, summary, created_at, updated_at) VALUES (?, ?, ?, 'inc', 'high', 'detected', 's', ?, ?)",
                (cls.incident_id, cls.tenant_id, cls.asset_id, utc_now(), utc_now()),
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

    def test_propose_stores_derived_risk_level(self) -> None:
        expected = {
            "preserve_evidence": "medium",
            "rotate_secret": "high",
            "revoke_sessions": "critical",
            "disable_account": "critical",
            "isolate_device": "critical",
        }
        for action, want in expected.items():
            resp = self.client.post(
                f"/api/v1/soc/incidents/{self.incident_id}/propose-response",
                json={"action_type": action, "target_ref": "user:1", "reason": "risk class test"},
                headers=self.headers,
            )
            self.assertEqual(resp.status_code, 201, f"{action}: {resp.text}")
            approval_id = resp.json()["data"]["approval_id"]
            with db_session(tenant_id=self.tenant_id) as conn:
                row = conn.execute("SELECT risk_level FROM approval_requests WHERE id = ?", (approval_id,)).fetchone()
            self.assertEqual(row["risk_level"], want, action)

    def test_approvals_list_enriched_with_risk_preview(self) -> None:
        resp = self.client.post(
            f"/api/v1/soc/incidents/{self.incident_id}/propose-response",
            json={"action_type": "revoke_sessions", "target_ref": "user:2", "reason": "preview test"},
            headers=self.headers,
        )
        self.assertEqual(resp.status_code, 201, resp.text)
        items = self.client.get("/api/v1/approvals?status=pending", headers=self.headers).json()["data"]["items"]
        self.assertTrue(items)
        for item in items:
            risk = item.get("risk")
            self.assertIsNotNone(risk, item)
            self.assertEqual(set(risk), {"class", "label", "risk_level", "reversible", "externally_visible", "consequence", "consequence_ar"})
            self.assertIn(risk["class"], (0, 1, 2, 3))
            self.assertTrue(risk["consequence"])
            self.assertTrue(risk["consequence_ar"])
        revoke = [i for i in items if i["action_type"] == "soc.revoke_sessions"][0]
        self.assertEqual(revoke["risk"]["class"], 3)
        self.assertEqual(revoke["risk"]["risk_level"], "critical")
        self.assertFalse(revoke["risk"]["reversible"])


if __name__ == "__main__":
    unittest.main()
