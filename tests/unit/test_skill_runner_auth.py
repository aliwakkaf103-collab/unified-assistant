from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "apps/skill_runner", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("a30_skill_runner_main", ROOT_DIR / "apps/skill_runner/main.py")
runner_main = importlib.util.module_from_spec(_spec)
sys.modules["a30_skill_runner_main"] = runner_main
_spec.loader.exec_module(runner_main)

BODY = {"tenant_id": "t", "manifest": {}, "inputs": {}, "approval_valid": True}


class TestRunnerAuth(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(runner_main.app)

    def test_token_required_when_configured(self):
        with patch.dict(os.environ, {"SKILL_RUNNER_TOKEN": "s3cret", "APP_ENV": "development"}):
            self.assertEqual(self.client.post("/execute", json=BODY).status_code, 401)
            self.assertEqual(self.client.post("/execute", json=BODY, headers={"X-Runner-Token": "wrong"}).status_code, 401)
            r = self.client.post("/execute", json=BODY, headers={"X-Runner-Token": "s3cret"})
            self.assertNotEqual(r.status_code, 401)  # authenticated; manifest validation then reports ok=false

    def test_production_without_token_fails_closed(self):
        client = TestClient(runner_main.app, raise_server_exceptions=False)
        with patch.dict(os.environ, {"APP_ENV": "production"}), patch.object(
            runner_main.SkillSandboxRunner, "execute_skill", side_effect=AssertionError("must not run unauthenticated")
        ):
            os.environ.pop("SKILL_RUNNER_TOKEN", None)
            self.assertEqual(client.post("/execute", json=BODY).status_code, 503)

    def test_dev_without_token_still_open_and_health_open(self):
        with patch.dict(os.environ, {"APP_ENV": "development"}):
            os.environ.pop("SKILL_RUNNER_TOKEN", None)
            self.assertNotIn(self.client.post("/execute", json=BODY).status_code, (401, 503))
        with patch.dict(os.environ, {"SKILL_RUNNER_TOKEN": "s3cret"}):
            self.assertEqual(self.client.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()
