"""Embedded worker: flag off by default, poke wakes the idle wait, loop runs and stops, heartbeat feeds readiness."""
from __future__ import annotations

import os
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / pkg))

from app import embedded_worker as ew  # noqa: E402


class EmbeddedWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        ew._stop.clear()
        ew._wake.clear()
        ew.LOCAL_HEARTBEAT["at"] = None

    def test_off_by_default(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("A30_EMBEDDED_WORKER", None)
            self.assertFalse(ew.enabled())
            self.assertFalse(ew.start())

    def test_poke_wakes_wait(self) -> None:
        threading.Timer(0.1, ew.poke).start()
        t0 = time.monotonic()
        ew.wait_for_work(30)
        self.assertLess(time.monotonic() - t0, 5)

    def test_idle_wait_beats_heartbeat(self) -> None:
        ew.LOCAL_HEARTBEAT["at"] = None
        threading.Timer(0.2, ew.poke).start()
        ew.wait_for_work(30)
        self.assertIsNotNone(ew.LOCAL_HEARTBEAT["at"])

    def test_loop_runs_beats_and_stops(self) -> None:
        import worker.main as wm

        calls = {"n": 0}

        def fake_process(queue=None):
            calls["n"] += 1
            ew.stop()
            return 0

        with patch.object(wm, "process_pending_tasks", fake_process), patch.object(wm, "dispatch_outbox_events", lambda **k: 0), patch.object(
            wm, "check_stale_agent_heartbeats", lambda: 0
        ), patch.object(wm, "run_gmail_maintenance_safely", lambda: None), patch.object(wm, "run_retention_sweep_safely", lambda: None), patch.object(
            wm, "run_credential_sweep_safely", lambda: None
        ), patch.object(wm, "run_budget_warnings_safely", lambda: None):
            wm.run_forever(embedded=True)
        self.assertEqual(calls["n"], 1)
        self.assertIsNotNone(ew.local_heartbeat_age_seconds())

    def test_readiness_uses_local_heartbeat(self) -> None:
        from app.readiness import worker_heartbeat_age_seconds

        self.assertIsNone(ew.local_heartbeat_age_seconds())
        ew.beat()
        self.assertLessEqual(worker_heartbeat_age_seconds(), 2)


if __name__ == "__main__":
    unittest.main()
