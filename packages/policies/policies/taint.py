"""Tainted propagation: content from untrusted sources is data, never an instruction.

A task is tainted when its input says so (`input.tainted` is true) or names an untrusted source
(`input.source`: email, web, message, document, monitor). Taint only spreads: a child task
inherits it from its parent and from any dependency, and nothing in the input can clear it
once a parent carries it. A tainted task never auto-approves anything above read-only (risk
low); a human approval is still honoured.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

UNTRUSTED_SOURCES = frozenset({"email", "web", "message", "document", "monitor"})


def load_input(raw: Any) -> dict[str, Any]:
    """Task input as stored: a JSON string (SQLite) or an already parsed dict (PostgreSQL JSONB)."""
    if isinstance(raw, Mapping):
        return dict(raw)
    if isinstance(raw, (str, bytes)):
        try:
            value = json.loads(raw)
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}
    return {}


def is_tainted(task_input: Mapping[str, Any] | None) -> bool:
    if not task_input:
        return False
    if task_input.get("tainted") is True:
        return True
    return str(task_input.get("source") or "").strip().lower() in UNTRUSTED_SOURCES


def apply_taint(task_input: Mapping[str, Any] | None, *inherit_from: Mapping[str, Any] | None) -> dict[str, Any]:
    """Return a copy of task_input with tainted set when it, or any parent/dependency input, is tainted."""
    out = dict(task_input or {})
    if is_tainted(out) or any(is_tainted(p) for p in inherit_from):
        out["tainted"] = True
    return out


def any_tainted(inputs: Iterable[Mapping[str, Any] | None]) -> bool:
    return any(is_tainted(i) for i in inputs)
