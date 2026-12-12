from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.transactional_mail import _retry_delays, send_with_retry  # noqa: E402


class TestRetryBadEnv(unittest.TestCase):
    def test_malformed_base_delay_falls_back(self):
        for bad in ("abc", "nan", "inf", "-5"):
            with patch.dict(os.environ, {"A30_MAIL_RETRY_BASE_DELAY": bad, "A30_MAIL_RETRY_ATTEMPTS": "3"}):
                self.assertEqual(_retry_delays(), [1.0, 2.0])

    def test_send_with_retry_survives_bad_env(self):
        calls = []

        def send():
            calls.append(1)
            return len(calls) == 2

        with patch.dict(os.environ, {"A30_MAIL_RETRY_BASE_DELAY": "oops"}):
            self.assertTrue(send_with_retry(send, sleep=lambda _d: None))
        self.assertEqual(len(calls), 2)

    def test_valid_value_respected(self):
        with patch.dict(os.environ, {"A30_MAIL_RETRY_BASE_DELAY": "0.5", "A30_MAIL_RETRY_ATTEMPTS": "3"}):
            self.assertEqual(_retry_delays(), [0.5, 1.0])


if __name__ == "__main__":
    unittest.main()
