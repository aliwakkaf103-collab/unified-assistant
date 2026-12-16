import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import auto_title, observability  # noqa: E402
from app.services import budget, voice  # noqa: E402


class TestSilentFailuresLeaveATrace(unittest.TestCase):
    def test_voice_usage_failure_is_logged_not_raised(self):
        call = SimpleNamespace(model="m", tokens_in=1, tokens_out=1, tokens_estimated=False)
        with mock.patch.object(budget, "record_actual_usage", side_effect=RuntimeError("db down")), \
                mock.patch.object(observability, "log_event") as log:
            voice.record_voice_usage(object(), tenant_id="t1", user_id=None, project_id=None, purpose="tts", call=call)
        self.assertEqual(log.call_args.args[0], "voice.usage_record_failed")
        self.assertEqual(log.call_args.kwargs["error_type"], "RuntimeError")
        self.assertNotIn("db down", str(log.call_args))

    def test_auto_title_audit_failure_is_logged_not_raised(self):
        from app import helpers
        with mock.patch.object(helpers, "record_audit_event", side_effect=ValueError("x")), \
                mock.patch.object(observability, "log_event") as log:
            auto_title._record(object(), "t1", "c1", "a title", 4)
        self.assertEqual(log.call_args.args[0], "auto_title.audit_failed")
        self.assertEqual(log.call_args.kwargs["error_type"], "ValueError")


if __name__ == "__main__":
    unittest.main()
