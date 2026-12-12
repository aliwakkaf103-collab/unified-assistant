"""B066: no unauthenticated share/public URL surface.

There is no share-link feature today (03_Archive/A30_AI_Executive/docs-history/B066-share-link-expiry-review.md, repo root). This guard
fails if a route whose path contains "share" or "public" ever appears without auth
dependencies, so a future share-link cannot ship anonymous by accident.
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_APP = ROOT / "apps" / "api" / "app"

SUSPICIOUS = re.compile(r"share|public", re.IGNORECASE)

# Deliberately anonymous routes matching the pattern, with their reason.
ALLOWLIST = {
    ("main.py", "public_status"): "freeze notice boolean only, no secrets; unauthenticated by design",
}


def _routes():
    for path in sorted(API_APP.rglob("*.py")):
        src = path.read_text()
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                d = ast.unparse(dec)
                m = re.match(r"(app|router)\.(get|post|put|patch|delete)\(", d)
                if m:
                    yield path.name, node, dec


def _decorator_has_auth(dec: ast.expr) -> bool:
    text = ast.unparse(dec)
    return "Depends(" in text or "dependencies" in text


def test_share_and_public_routes_are_authenticated():
    offenders = []
    for fname, node, dec in _routes():
        d = ast.unparse(dec)
        route_match = re.search(r"[\']([^\']+)[\']", d)
        route = route_match.group(1) if route_match else ""
        if not SUSPICIOUS.search(route):
            continue
        # auth may come from the decorator's dependencies= or a Depends() in the signature
        args = ast.unparse(node.args)
        if (fname, node.name) in ALLOWLIST:
            continue
        if not _decorator_has_auth(dec) and "Depends(" not in args:
            offenders.append(f"{fname}:{node.lineno} {node.name} {route}")
    assert not offenders, "share/public routes without auth dependencies:\n" + "\n".join(offenders)
