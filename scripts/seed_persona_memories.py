#!/usr/bin/env python3
"""Seed the owner's persona facts into A30 memory (stage 2a of PERSONAL_KNOWLEDGE_FLOW.md).

Reads a JSON seed list (default: seeds/persona_seed.local.json, copy seeds/persona_seed.example.json and fill it in; the .local file is gitignored), logs in to a
running A30 API, and creates one memory item per entry with
source "seed-persona-v1". Items enter as *candidates* — nothing becomes
active without approval, which is the owner's gate. Pass --approve to promote
each created item to active after he approved the list.

Usage:
    python scripts/seed_persona_memories.py \
        --api-url http://localhost:8000 \
        --email ali@example.com --password '...' [--approve]

The password can also come from the A30_SEED_PASSWORD env var so it never
appears in shell history.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

import httpx

DEFAULT_SEED_FILE = os.path.join(os.path.dirname(__file__), "..", "seeds", "persona_seed.local.json")
SEED_SOURCE = "seed-persona-v1"


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed persona memories into a running A30 API.")
    parser.add_argument("--api-url", required=True, help="Base URL of the API, e.g. http://localhost:8000")
    parser.add_argument("--email", required=True, help="Account email to log in with")
    parser.add_argument("--password", default=os.getenv("A30_SEED_PASSWORD"), help="Account password (or set A30_SEED_PASSWORD)")
    parser.add_argument("--file", default=DEFAULT_SEED_FILE, help="Seed JSON file (default: seeds/persona_seed.local.json, copy seeds/persona_seed.example.json and fill it in; the .local file is gitignored)")
    parser.add_argument("--approve", action="store_true", help="Also approve each created item (the owner's gate)")
    args = parser.parse_args()

    password = args.password or getpass.getpass("A30 account password: ")

    with open(args.file, encoding="utf-8") as fh:
        seeds = json.load(fh)
    if not isinstance(seeds, list) or not seeds:
        print("seed file must contain a non-empty JSON list", file=sys.stderr)
        return 2

    base = args.api_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=60) as client:
        login = client.post("/api/v1/auth/session", json={"email": args.email, "password": password})
        if login.status_code != 200:
            print(f"login failed: {login.status_code} {login.text[:300]}", file=sys.stderr)
            return 1
        data = login.json()["data"]
        # Bearer auth from the response body: works over plain HTTP (local
        # testing) where Secure cookies are not sent, and everywhere else.
        headers = {"X-CSRF-Token": data["csrf_token"], "Authorization": f"Bearer {data['access_token']}"}

        created: list[tuple[str, str]] = []
        for entry in seeds:
            payload = {
                "subject": entry["subject"],
                "memory_type": entry.get("memory_type", "semantic"),
                "category": entry.get("category", "fact"),
                "content": entry["content"],
                "source": SEED_SOURCE,
                "sensitivity": entry.get("sensitivity", "internal"),
                "confidence": entry.get("confidence", 0.8),
            }
            res = client.post("/api/v1/memory/items", json=payload, headers=headers)
            if res.status_code != 201:
                print(f"FAILED to create '{entry['subject']}': {res.status_code} {res.text[:300]}", file=sys.stderr)
                continue
            item_id = res.json()["data"]["id"]
            created.append((item_id, entry["subject"]))
            print(f"candidate  {item_id}  {entry['subject']}")

        if args.approve:
            for item_id, subject in created:
                res = client.post(f"/api/v1/memory/items/{item_id}/approve", json={"decision": "active"}, headers=headers)
                status = "active" if res.status_code == 200 else f"approve failed ({res.status_code})"
                print(f"{status:>10}  {item_id}  {subject}")

    print(f"\nDone: {len(created)}/{len(seeds)} items created as candidates" + (" and approved." if args.approve else ". Re-run with --approve after the owner approves the list."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
