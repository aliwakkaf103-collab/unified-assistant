from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/providers"):
    path = str(ROOT_DIR / pkg)
    if path not in sys.path:
        sys.path.insert(0, path)

from providers.router import ModelRouter
from worker import main as worker_main


class TestProviderSelectionAndWorkerPreflightP93(unittest.TestCase):
    def test_auto_mode_discovers_all_configured_real_providers(self) -> None:
        env = {
            "APP_ENV": "production",
            "MODEL_PROVIDER": "auto",
            "OPENAI_API_KEY": "sk-" + "a" * 40,
            "GEMINI_API_KEY": "gk-" + "b" * 40,
        }
        with patch.dict(os.environ, env, clear=True):
            router = ModelRouter()
        self.assertEqual(set(router.providers), {"openai", "gemini"})

    def test_explicit_openai_mode_does_not_fallback_to_gemini(self) -> None:
        env = {
            "APP_ENV": "production",
            "MODEL_PROVIDER": "openai",
            "OPENAI_API_KEY": "sk-" + "a" * 40,
            "GEMINI_API_KEY": "gk-" + "b" * 40,
        }
        with patch.dict(os.environ, env, clear=True):
            router = ModelRouter()
        self.assertEqual(set(router.providers), {"openai"})

    def test_explicit_provider_without_matching_key_fails_closed(self) -> None:
        env = {
            "APP_ENV": "production",
            "MODEL_PROVIDER": "openai",
            "GEMINI_API_KEY": "gk-" + "b" * 40,
        }
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "requires its matching API key"):
                ModelRouter()

    def test_mock_provider_is_development_only(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "production", "MODEL_PROVIDER": "mock"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "forbidden"):
                ModelRouter()
        with patch.dict(os.environ, {"APP_ENV": "development", "MODEL_PROVIDER": "mock"}, clear=True):
            self.assertEqual(set(ModelRouter().providers), {"mock"})

    def test_worker_runs_security_preflight_before_processing(self) -> None:
        with (
            patch.object(worker_main, "validate_security_config") as validate,
            patch.object(worker_main, "init_db") as init_db,
            patch.object(worker_main, "RedisTaskQueue"),
            patch.object(worker_main, "process_pending_tasks", side_effect=KeyboardInterrupt),
        ):
            with self.assertRaises(KeyboardInterrupt):
                worker_main.run_forever()
        validate.assert_called_once_with()
        init_db.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
