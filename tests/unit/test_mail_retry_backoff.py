"""G09: transactional mail delivery retry with backoff."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/contracts"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("APP_ENV", "development")

from app.services import transactional_mail as tm  # noqa: E402


class TestSendWithRetry(unittest.TestCase):
    def test_first_attempt_success_no_sleep(self) -> None:
        calls = []
        ok = tm.send_with_retry(lambda: calls.append(1) or True, sleep=lambda d: None)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 1)

    def test_retries_until_success_with_doubling_backoff(self) -> None:
        outcomes = iter([False, False, True])
        sleeps: list[float] = []
        ok = tm.send_with_retry(lambda: next(outcomes), sleep=sleeps.append)
        self.assertTrue(ok)
        self.assertEqual(sleeps, [1.0, 2.0])

    def test_exhausts_attempts_and_returns_false(self) -> None:
        attempts = []
        ok = tm.send_with_retry(lambda: attempts.append(1) or False, sleep=lambda d: None)
        self.assertFalse(ok)
        self.assertEqual(len(attempts), 3)  # default A30_MAIL_RETRY_ATTEMPTS

    def test_env_overrides_attempts_and_base_delay(self) -> None:
        outcomes = iter([False, False, False, False, True])
        sleeps: list[float] = []
        with patch.dict(os.environ, {"A30_MAIL_RETRY_ATTEMPTS": "5", "A30_MAIL_RETRY_BASE_DELAY": "0.5"}):
            ok = tm.send_with_retry(lambda: next(outcomes), sleep=sleeps.append)
        self.assertTrue(ok)
        self.assertEqual(sleeps, [0.5, 1.0, 2.0, 4.0])

    def test_gmail_path_uses_retry_before_falling_through(self) -> None:
        outcomes = iter([False, True])
        with patch.object(tm, "_gmail_connection_token", return_value="tok"), \
             patch.object(tm, "owner_gmail_token", return_value=None), \
             patch.object(tm, "_send_via_gmail_api", side_effect=lambda t, m: next(outcomes)), \
             patch.object(tm, "check_mail_rate_guard", return_value=None), \
             patch.dict(os.environ, {"A30_MAIL_RETRY_BASE_DELAY": "0"}):
            channel = tm._send_with_channels(
                object(),
                recipient="u@x.com",
                kind="welcome",
                build_message=lambda s: object(),
                strict=False,
                log_context="x",
            )
        self.assertEqual(channel, "gmail")


if __name__ == "__main__":
    unittest.main()
