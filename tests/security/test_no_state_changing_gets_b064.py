"""B064: GET routes must not change state (HTTP safe-method semantics).

Walks every apps/api handler with ast and fails if a GET handler body contains
write SQL. Three handlers are allowlisted with their rationale; adding a fourth
requires editing this list, which is the review gate.

Helper-level writes that every request performs (device-token last_used heartbeat,
usage metering) live in dependencies/helpers, not in handler bodies, and are
documented in 03_Archive/A30_AI_Executive/docs-history/B064-state-changing-get-review.md (repo root).
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_APP = ROOT / "apps" / "api" / "app"

WRITE_RE = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|REPLACE\s+INTO)\b", re.IGNORECASE)

# file -> function name of GET handlers allowed to write, with the reason.
ALLOWLIST = {
    ("device_pairing.py", "device_poll_commands"): "device RPC-over-GET poll marks commands delivered; bounded by the expiry sweep (op13)",
    ("auth_api.py", "_google_signin_redirect"): "OAuth redirect target must persist the sign-in; state is validated and single-use",
    ("integrations_api.py", "_google_oauth_browser_callback"): "OAuth redirect target must persist the connection; state is validated and single-use",
}


def _get_handlers():
    for path in sorted(API_APP.rglob("*.py")):
        src = path.read_text()
        tree = ast.parse(src)
        funcs = {
            node.name: node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if re.match(r"(app|router)\.get\(", ast.unparse(dec)):
                    yield path.name, node
                    break
        # register-style extraction: app.get(...)(handler_fn) inside register_*()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Call):
                continue
            inner = node.func
            if not isinstance(inner.func, ast.Attribute) or inner.func.attr != "get":
                continue
            if not isinstance(inner.func.value, ast.Name) or inner.func.value.id not in ("app", "router"):
                continue
            if node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in funcs:
                yield path.name, funcs[node.args[0].id]


def test_no_state_changing_get_handlers():
    offenders = []
    allowlisted = set(ALLOWLIST)
    for fname, node in _get_handlers():
        strings = [n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
        writes = sorted({w for s in strings for w in WRITE_RE.findall(s)})
        if not writes:
            continue
        key = (fname, node.name)
        if key in allowlisted:
            allowlisted.discard(key)
            continue
        offenders.append(f"{fname}:{node.lineno} {node.name} -> {writes}")
    assert not offenders, "state-changing GET handlers found (add to the allowlist only with a documented reason):\n" + "\n".join(offenders)
    assert not allowlisted, f"allowlist entries with no matching GET handler (stale): {allowlisted}"
