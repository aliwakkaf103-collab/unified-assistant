"""Run the executable unified acceptance scenario as part of the gate."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]


def test_unified_acceptance_scenario() -> None:
    env = dict(os.environ, APP_ENV="test")
    proc = subprocess.run(
        [sys.executable, str(ROOT_DIR / "scripts" / "unified_acceptance.py")],
        cwd=ROOT_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, f"acceptance scenario failed:\n{proc.stdout}\n{proc.stderr}"
    assert proc.stdout.count("PASS") == 10
