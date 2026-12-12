"""S27: secrets-redaction sweep over EVERY raw logger call.

log_event() redacts secret-shaped fields (H05 + follow-up), but direct
logger.info/warning/error/exception calls bypass it. This AST scan fails the
build if any such call:
  - interpolates a sensitive-named variable into an f-string message,
  - passes a sensitive-named variable as a format argument,
  - or passes an extra={} dict with a sensitive-looking key.

Names follow app.log_redaction.SENSITIVE_KEY_RE so both guards agree.
"""
from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.log_redaction import SENSITIVE_KEY_RE  # noqa: E402

SCAN_DIRS = ("apps/api", "apps/worker", "apps/skill_runner", "packages")
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}
SKIP_PARTS = {"__pycache__", ".venv", "node_modules"}


def _sensitive_names(node: ast.AST) -> list[str]:
    """Names/attributes inside an expression whose spelling looks secret."""
    hits: list[str] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Name) and SENSITIVE_KEY_RE.search(sub.id):
            hits.append(sub.id)
        elif isinstance(sub, ast.Attribute) and SENSITIVE_KEY_RE.search(sub.attr):
            hits.append(sub.attr)
    return hits


class TestLoggerCallsCarryNoSecrets(unittest.TestCase):
    def test_scan_all_logger_calls(self) -> None:
        offenders: list[str] = []
        scanned = 0
        for sub in SCAN_DIRS:
            for path in (ROOT_DIR / sub).rglob("*.py"):
                if SKIP_PARTS & set(path.parts):
                    continue
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    func = node.func
                    if not (isinstance(func, ast.Attribute) and func.attr in LOG_METHODS):
                        continue
                    if not (isinstance(func.value, ast.Name) and func.value.id == "logger"):
                        continue
                    scanned += 1
                    rel = f"{path.relative_to(ROOT_DIR)}:{node.lineno}"
                    for arg in node.args:
                        if isinstance(arg, ast.JoinedStr):
                            for name in _sensitive_names(arg):
                                offenders.append(f"{rel} f-string interpolates {name}")
                        elif isinstance(arg, ast.Constant):
                            continue
                        else:
                            for name in _sensitive_names(arg):
                                offenders.append(f"{rel} passes {name} as a log argument")
                    for kw in node.keywords:
                        if kw.arg == "exc_info" or kw.arg is None:
                            continue
                        if kw.arg and SENSITIVE_KEY_RE.search(kw.arg):
                            offenders.append(f"{rel} keyword {kw.arg}")
                        for name in _sensitive_names(kw.value):
                            offenders.append(f"{rel} keyword value references {name}")
        self.assertGreater(scanned, 20, "scan must actually find the logger calls")
        self.assertEqual(offenders, [], "raw logger calls carry sensitive-looking values")

    def test_scan_catches_a_planted_secret(self) -> None:
        tree = ast.parse('logger.error("login failed for %s", password)\n')
        call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call))
        names = _sensitive_names(call.args[1])
        self.assertEqual(names, ["password"])


if __name__ == "__main__":
    unittest.main()
