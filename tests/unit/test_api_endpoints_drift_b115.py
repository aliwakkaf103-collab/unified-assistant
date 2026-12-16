"""B115: the drift checker passes on the committed file and fails on a stale one."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_api_endpoints_drift.py"
GENERATED = ROOT / "docs" / "API_ENDPOINTS.generated.md"


def _run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *(str(a) for a in args)],
        capture_output=True, text=True, timeout=300,
    )


def test_committed_generated_file_is_fresh() -> None:
    result = _run()
    assert result.returncode == 0, result.stderr or result.stdout


def test_stale_file_is_rejected(tmp_path: Path) -> None:
    stale = tmp_path / "stale.md"
    text = GENERATED.read_text(encoding="utf-8")
    assert "Operations: **" in text
    stale.write_text(text.replace("Operations: **", "Operations: **999 stale; real count ", 1), encoding="utf-8")
    result = _run(stale)
    assert result.returncode == 1
    assert "stale" in (result.stderr + result.stdout).lower()
