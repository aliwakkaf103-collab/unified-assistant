#!/usr/bin/env python3
"""Unauthenticated live probe for Waves 5-8 (read-only in effect).

One request per route, no credentials, no body beyond '{}', polite delay. A protected route
must answer 401 UNAUTHENTICATED before any handler runs, so nothing is written. This proves
the route is deployed and gated. It does NOT prove the op works (that needs a session).
Usage: python3 scripts/live_probe_unauth.py http://localhost:8000 [--json out.json]
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

Z = "00000000-0000-4000-8000-000000000000"
# (op, method, path, expected_status_set)
ROUTES = [
    ("S04", "POST", "/api/v1/auth/password/change", {401}),
    ("S05", "GET", "/api/v1/auth/sessions", {401}),
    ("S06", "DELETE", f"/api/v1/auth/sessions/{Z}", {401}),
    ("S07", "POST", "/api/v1/auth/logout-all", {401}),
    ("S08", "PATCH", f"/api/v1/tenants/{Z}/members/{Z}/role", {401}),
    ("P10/P13", "PATCH", f"/api/v1/memory/items/{Z}", {401}),
    ("P15", "POST", f"/api/v1/agents/definitions/{Z}/clone", {401}),
    ("P27/S30", "GET", "/api/v1/admin/health", {401}),
    ("S24", "DELETE", f"/api/v1/documents/{Z}", {401}),
    ("S25", "POST", "/api/v1/admin/retention/sweep", {401}),
    ("S26", "GET", "/api/v1/admin/audit-export", {401}),
    ("W24", "PATCH", f"/api/v1/conversations/{Z}", {401}),
    ("W24", "POST", f"/api/v1/conversations/{Z}/pin", {401}),
    ("W25", "GET", "/api/v1/conversations/search?q=x", {401}),
    ("P02", "POST", f"/api/v1/conversations/{Z}/share-summary", {401}),
    ("P11", "POST", "/api/v1/memory/import", {401}),
    ("P17", "GET", "/api/v1/skill-runs", {401}),
    ("P19", "GET", "/api/v1/notifications", {401}),
    ("S31", "POST", "/api/v1/tasks", {401}),
    ("S32", "POST", f"/api/v1/tasks/{Z}/retry", {401}),
    ("S33", "GET", "/api/v1/dead-letter/tasks", {401}),
    ("W27", "POST", "/api/v1/memory/items/bulk-decide", {401}),
    ("W28", "POST", "/api/v1/documents/upload", {401}),
    ("W29/P14", "GET", "/api/v1/users/me/preferences", {401}),
    ("P03", "POST", "/api/v1/digest/daily", {401}),
    ("P06", "GET", f"/api/v1/tasks/{Z}/comments", {401}),
    ("P07", "GET", f"/api/v1/tasks/{Z}/timeline", {401}),
    ("P16", "GET", "/api/v1/skill-templates", {401}),
    ("P21", "POST", "/api/v1/contacts/import", {401}),
    ("P23", "POST", f"/api/v1/documents/{Z}/reindex", {401}),
    ("P24", "GET", "/api/v1/knowledge/citations?q=x", {401}),
    ("P28", "GET", "/api/v1/onboarding", {401}),
    ("P32", "GET", "/api/v1/public/status", {200}),
]


def hit(base: str, method: str, path: str):
    data = b"{}" if method in ("POST", "PUT", "PATCH") else None
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json", "User-Agent": "a30-unauth-probe/1"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read(400).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(400).decode("utf-8", "replace")
    except Exception as e:  # network
        return 0, repr(e)


def main() -> int:
    base = sys.argv[1].rstrip("/")
    out = []
    for op, method, path, expect in ROUTES:
        status, body = hit(base, method, path)
        code = ""
        try:
            code = json.loads(body).get("error", {}).get("code", "")
        except Exception:
            pass
        ok = status in expect
        out.append({"op": op, "method": method, "path": path.split("?")[0], "status": status, "code": code, "as_expected": ok})
        print(f"{'OK ' if ok else 'BAD'} {op:8} {method:6} {path.split('?')[0][:60]:60} {status} {code}")
        time.sleep(0.4)
    if "--json" in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
    return 0 if all(r["as_expected"] for r in out) else 1


if __name__ == "__main__":
    sys.exit(main())
