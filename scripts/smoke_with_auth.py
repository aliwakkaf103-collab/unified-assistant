#!/usr/bin/env python3
"""H01 Post-deploy smoke WITH an auth token.

Logs in with credentials from the environment, then runs postdeploy_smoke.py with
the resulting access token so the authenticated checks run (instead of SKIP).
The password and token are never printed.

  A30_SMOKE_EMAIL=... A30_SMOKE_PASSWORD=... python scripts/smoke_with_auth.py

Exit codes: 0 all pass, 1 smoke failure, 2 could not obtain a token.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

UA = "Mozilla/5.0 (compatible; A30-smoke/1.0)"  # Cloudflare Pages answers 403 to the default urllib agent
API = os.environ.get("API", "http://localhost:8000").rstrip("/")


def login(api: str, email: str, password: str, *, timeout: int = 60, opener=urllib.request.urlopen) -> str:
    body = json.dumps({"email": email, "password": password}).encode()
    req = urllib.request.Request(
        f"{api}/api/v1/auth/session", data=body, headers={"Content-Type": "application/json", "User-Agent": UA}, method="POST"
    )
    try:
        with opener(req, timeout=timeout) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"login rejected with HTTP {exc.code}") from None
    token = (payload.get("data") or {}).get("access_token")
    if not token:
        raise RuntimeError("login response had no access_token (an email code step may be required)")
    return str(token)


def main() -> int:
    email, password = os.environ.get("A30_SMOKE_EMAIL", ""), os.environ.get("A30_SMOKE_PASSWORD", "")
    if not email or not password:
        print("A30_SMOKE_EMAIL and A30_SMOKE_PASSWORD are required", file=sys.stderr)
        return 2
    try:
        token = login(API, email, password)
    except Exception as exc:  # message never contains the password
        print(f"could not obtain token: {exc}", file=sys.stderr)
        return 2
    smoke = Path(__file__).with_name("postdeploy_smoke.py")
    return subprocess.run([sys.executable, str(smoke)], env={**os.environ, "TOKEN": token}).returncode


if __name__ == "__main__":
    sys.exit(main())
