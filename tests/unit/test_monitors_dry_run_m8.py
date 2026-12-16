"""The monitors dry-run script: scenario mode passes end to end on sqlite, refuses non-scratch Postgres, probe writes nothing."""
from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = str(ROOT / "scripts/monitors_dry_run.py")


def run(args, env_extra):
    env = {**os.environ, **env_extra}
    env.pop("A30_MONITOR_URLS", None) if "A30_MONITOR_URLS" not in env_extra else None
    return subprocess.run([sys.executable, SCRIPT, *args], env=env, capture_output=True, text=True, timeout=90)


class TestDryRun(unittest.TestCase):
    def test_scenario_passes_on_temp_sqlite(self) -> None:
        env = {k: "" for k in ("DATABASE_URL",)}
        r = run([], env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr[-500:])
        self.assertIn("RESULT: ALL PASS", r.stdout)
        self.assertNotIn("FAIL ", r.stdout)

    def test_refuses_postgres_without_flag(self) -> None:
        r = run([], {"DATABASE_URL": "postgresql://u@localhost/never"})
        self.assertEqual(r.returncode, 2)
        self.assertIn("Refusing", r.stderr)

    def test_probe_is_read_only(self) -> None:
        f = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        f.close()
        try:
            env = {"DATABASE_URL": f"sqlite:///{f.name}", "A30_MONITOR_URLS": "http://127.0.0.1:9/"}
            subprocess.run([sys.executable, "-c", "import sys;sys.path[:0]=['apps/api'];from app.db import init_db;init_db()"], env={**os.environ, **env}, cwd=ROOT, capture_output=True, timeout=60)

            def counts():
                c = sqlite3.connect(f.name)
                try:
                    return [c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("notifications", "tasks", "audit_events", "users")]
                finally:
                    c.close()

            before = counts()
            r = run(["--probe"], env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr[-400:])
            self.assertIn("nothing written", r.stdout)
            self.assertIn("unreachable", r.stdout)
            self.assertEqual(counts(), before)
        finally:
            os.remove(f.name)


if __name__ == "__main__":
    unittest.main()
