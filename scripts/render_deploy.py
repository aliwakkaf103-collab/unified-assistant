#!/usr/bin/env python3
"""H02 Trigger a Render deploy through the Render API (free tier: no extra cost).

Dry-run by default: prints the request it WOULD send. Pass --go to send it.

  RENDER_API_KEY=... python scripts/render_deploy.py --service srv-xxxx [--clear-cache] [--go]

The API key is read from the environment only and is never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request

BASE = "https://api.render.com/v1"


def build_request(service_id: str, api_key: str, *, clear_cache: bool = False) -> urllib.request.Request:
    if not service_id.startswith("srv-"):
        raise ValueError("service id must look like srv-xxxxxxxx")
    body = json.dumps({"clearCache": "clear" if clear_cache else "do_not_clear"}).encode()
    return urllib.request.Request(
        f"{BASE}/services/{service_id}/deploys",
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json", "Content-Type": "application/json"},
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--service", required=True)
    ap.add_argument("--clear-cache", action="store_true")
    ap.add_argument("--go", action="store_true", help="actually send the request")
    args = ap.parse_args(argv)
    key = os.environ.get("RENDER_API_KEY", "")
    if not key:
        print("RENDER_API_KEY is not set", file=sys.stderr)
        return 2
    req = build_request(args.service, key, clear_cache=args.clear_cache)
    print(f"{req.get_method()} {req.full_url} body={req.data.decode()}")
    if not args.go:
        print("dry run (add --go to send)")
        return 0
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read().decode() or "{}")
    print(f"deploy started: id={data.get('id')} status={data.get('status')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
