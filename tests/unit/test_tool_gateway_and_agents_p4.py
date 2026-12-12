from __future__ import annotations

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
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from domain import AutonomyLevel  # noqa: E402
from providers.tool_gateway import ProductionToolGateway  # noqa: E402
from worker.agents import AGENT_CATALOG, execute_agent_handoff  # noqa: E402


class TestToolGatewayAndAgentsP4(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_01_tool_gateway_schema_allowlist_and_shell_ban(self) -> None:
        gw = ProductionToolGateway()

        # Forbidden/unregistered shell tool
        r_shell = gw.execute("shell", {"cmd": "ls"}, tenant_id="t1", allowed_tools={"shell", "calculator"})
        self.assertFalse(r_shell.ok)

        # Schema validation failure (missing expression, unexpected key)
        r_bad = gw.execute("calculator", {"bad_key": 1}, tenant_id="t1", allowed_tools={"calculator"})
        self.assertFalse(r_bad.ok)

        # Safe arithmetic works; code injection rejected
        r_ok = gw.execute("calculator", {"expression": "2 + 3 * 4"}, tenant_id="t1", allowed_tools={"calculator"})
        self.assertTrue(r_ok.ok)
        self.assertEqual(r_ok.output["result"], 14.0)

        r_inj = gw.execute("calculator", {"expression": "__import__('os').system('id')"}, tenant_id="t1", allowed_tools={"calculator"})
        self.assertFalse(r_inj.ok)

        # Secret guard blocks API key in tool payload
        r_sec = gw.execute("knowledge_search", {"query": "sk-1234567890abcdefghijklmnop"}, tenant_id="t1", allowed_tools={"knowledge_search"})
        self.assertFalse(r_sec.ok)

    def test_02_side_effect_tool_requires_explicit_approval(self) -> None:
        gw = ProductionToolGateway()
        no_app = gw.execute(
            "external_notify",
            {"recipient": "user@example.com", "message": "hello"},
            tenant_id="t1",
            allowed_tools={"external_notify"},
            autonomy_level=AutonomyLevel.L4_DELEGATED,
            approval_valid=False,
        )
        self.assertFalse(no_app.ok)
        self.assertTrue(no_app.requires_approval)

        with_app = gw.execute(
            "external_notify",
            {"recipient": "user@example.com", "message": "hello"},
            tenant_id="t1",
            allowed_tools={"external_notify"},
            autonomy_level=AutonomyLevel.L4_DELEGATED,
            approval_valid=True,
        )
        self.assertTrue(with_app.ok)

    def test_03_all_7_specialized_agents_and_handoff_loop_prevention(self) -> None:
        expected = {"research", "coding", "data_analysis", "communication", "knowledge", "security_audit", "planning_coordination"}
        self.assertEqual(set(AGENT_CATALOG.keys()), expected)

        next_agent = execute_agent_handoff(from_agent="coding", to_agent="security_audit", visited_agents={"coding"})
        self.assertEqual(next_agent.agent_key, "security_audit")

        with self.assertRaises(RuntimeError):
            execute_agent_handoff(from_agent="security_audit", to_agent="coding", visited_agents={"coding", "security_audit"})

    def test_04_tools_and_agents_catalog_api(self) -> None:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        self.assertGreaterEqual(len(self.client.get("/api/v1/tools", headers=hdrs).json()["data"]["items"]), 4)
        self.assertEqual(len(self.client.get("/api/v1/agents/catalog", headers=hdrs).json()["data"]["items"]), 7)


if __name__ == "__main__":
    unittest.main()
