from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
API_DIR = ROOT_DIR / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.config import validate_security_config


BASE_ENV = {
    "APP_ENV": "production",
    "APP_SECRET_KEY": "a" * 48,
    "CORS_ALLOWED_ORIGINS": "https://console.example.com",
    "DATABASE_URL": "postgresql://app:strong-password@db:5432/a30",
    "MODEL_PROVIDER": "auto",
}


class TestProviderStartupGuardP93(unittest.TestCase):
    def test_production_accepts_real_provider_with_auto_selection(self) -> None:
        env = {**BASE_ENV, "OPENAI_API_KEY": "sk-" + "x" * 40}
        with patch.dict(os.environ, env, clear=True):
            validate_security_config()

    def test_production_rejects_missing_real_provider_keys(self) -> None:
        with patch.dict(os.environ, BASE_ENV, clear=True):
            with self.assertRaisesRegex(RuntimeError, "At least one real model provider key"):
                validate_security_config()

    def test_production_rejects_mock_and_unknown_provider_modes(self) -> None:
        for provider in ("mock", "stub", "unknown"):
            with self.subTest(provider=provider), patch.dict(
                os.environ,
                {**BASE_ENV, "MODEL_PROVIDER": provider, "GEMINI_API_KEY": "gk-" + "x" * 40},
                clear=True,
            ):
                with self.assertRaisesRegex(RuntimeError, "MODEL_PROVIDER"):
                    validate_security_config()

    def test_explicit_provider_requires_its_own_key(self) -> None:
        env = {**BASE_ENV, "MODEL_PROVIDER": "gemini", "OPENAI_API_KEY": "sk-" + "x" * 40}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "requires its matching API key"):
                validate_security_config()

    def test_staging_has_the_same_real_provider_requirement(self) -> None:
        env = {**BASE_ENV, "APP_ENV": "staging"}
        with patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "At least one real model provider key"):
                validate_security_config()


if __name__ == "__main__":
    unittest.main()
