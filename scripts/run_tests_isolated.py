#!/usr/bin/env python3
"""H09 Per-file isolated test runner (CI-safe replacement for run_tests_isolated.sh).

Each tests/**/test_*.py runs in its own pytest process (the modules set
DATABASE_URL/APP_ENV at import time, so one shared process mixes them up).
Differences from the shell script: sets PYTHONPATH itself, FAILS when pytest is
missing instead of printing "ok", can run files in parallel (-j N), and prints a
JSON summary line.

  python scripts/run_tests_isolated.py [-j 2] [--tests-dir tests] [--only substring]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG_DIRS = ("apps/api", "apps/worker", "apps/skill_runner", "packages/domain", "packages/contracts", "packages/policies", "packages/providers")


def build_env(root: Path = ROOT) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(root / p) for p in PKG_DIRS] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    env.update({"APP_ENV": "development", "A30_LOCKDOWN": "false"})
    return env


def discover(tests_dir: Path, only: str | None = None) -> list[Path]:
    files = sorted(tests_dir.rglob("test_*.py"))
    return [f for f in files if not only or only in str(f)]


def classify(returncode: int, output: str) -> str:
    if "No module named pytest" in output:
        return "error"
    if returncode == 0:
        return "pass"
    if returncode == 5:
        return "empty"  # pytest: no tests collected
    return "fail"


def run_one(path: Path, root: Path, env: dict[str, str]) -> dict:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", str(path)], cwd=root, env=env, capture_output=True, text=True)
    out = (proc.stdout + proc.stderr).strip()
    return {"file": str(path.relative_to(root)) if path.is_relative_to(root) else str(path),
            "result": classify(proc.returncode, out), "tail": out.splitlines()[-1] if out else ""}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("--tests-dir", default="tests")
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--only")
    args = ap.parse_args(argv)
    root = Path(args.root)
    env = build_env(root)
    files = discover(root / args.tests_dir, args.only)
    with ThreadPoolExecutor(max_workers=max(1, args.j)) as pool:
        results = list(pool.map(lambda f: run_one(f, root, env), files))
    for r in results:
        print(f"{r['result'].upper():5} {r['file']}: {r['tail']}")
    bad = [r for r in results if r["result"] != "pass"]
    print(json.dumps({"files": len(results), "passed": len(results) - len(bad), "not_passed": [r["file"] for r in bad]}))
    return 1 if bad or not results else 0


if __name__ == "__main__":
    sys.exit(main())
