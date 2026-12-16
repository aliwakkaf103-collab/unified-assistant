import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import chat_actions  # noqa: E402


class CallsLog(unittest.TestCase):
    def test_tool_names_and_outcome_logged_without_content(self):
        events = []
        with mock.patch.object(chat_actions, "run_call", lambda r, c, call: "time.now: ok"), \
             mock.patch.object(chat_actions, "db_session"), mock.patch.object(chat_actions, "record_audit_event"), \
             mock.patch("app.observability.log_event", lambda name, **kw: events.append((name, kw))):
            ctx = mock.Mock(tenant_id="t", user_id="u", correlation_id="c", trace_id="x")
            chat_actions.run_calls(None, ctx, [{"tool": "web.search", "args": {"query": "secret words"}}], "telegram")
        self.assertEqual(events[0][0], "chat.calls")
        self.assertEqual(events[0][1]["tools"], ["web.search"]); self.assertEqual(events[0][1]["outcome"], "success")
        self.assertNotIn("secret", str(events))
