#!/usr/bin/env python3
"""Encrypted pg_dump of the live Neon database (read-only on the database).

Usage: neon_backup.py --key-file NEON_API_KEY_FILE --pass-file PASSPHRASE_FILE --out DIR [--pg-bin DIR]
       [--report-url https://API/api/v1/ops/backup-report --report-token-file FILE]   (optional, see docs/BACKUP_STATUS.md)

Reads the Neon API key and the passphrase from files (never from argv or env, never printed),
asks the Neon API for the owner connection URI, runs pg_dump -Fc and writes
a30-neon-<UTC timestamp>.dump.enc (AES-256-CBC, pbkdf2) plus prints size, table count and sha256.
Decrypt: openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -in X.enc -out X.dump -pass file:PASS
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

# This repository is public: Neon identifiers are not committed. Supply them via
# environment variables NEON_PROJECT and NEON_BRANCH (required); NEON_DATABASE and
# NEON_ROLE are optional with the defaults below.
def _env(name: str, default: str = "") -> str:
    value = os.environ.get(name, default).strip()
    if not value:
        raise SystemExit(f"set {name} in the environment (not committed; repo is public)")
    return value


def neon(key: str, path: str) -> dict:
    req = urllib.request.Request("https://console.neon.tech/api/v2" + path,
                                 headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def report(url: str, token_file: str, payload: dict) -> None:
    """Optional: tell the app how the backup went. Never raises and never changes the exit code."""
    try:
        token = open(token_file).read().strip()
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception as exc:  # noqa: BLE001
        print("backup report not delivered:", type(exc).__name__, file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", required=True)
    ap.add_argument("--pass-file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pg-bin", default="")
    ap.add_argument("--report-url", default="")
    ap.add_argument("--report-token-file", default="")
    a = ap.parse_args()
    reporting = bool(a.report_url and a.report_token_file)
    key = open(a.key_file).read().strip()
    env = dict(os.environ)
    if a.pg_bin:
        env["PATH"] = a.pg_bin + os.pathsep + env["PATH"]
    project = _env("NEON_PROJECT")
    branch = _env("NEON_BRANCH")
    database = _env("NEON_DATABASE", "a30_ai_platform_migrated")
    role = _env("NEON_ROLE", "a30_app")
    uri = neon(key, f"/projects/{project}/connection_uri?branch_id={branch}&database_name={database}&role_name={role}")["uri"]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    os.makedirs(a.out, exist_ok=True)
    raw = os.path.join(a.out, f"a30-neon-{stamp}.dump")
    enc = raw + ".enc"
    r = subprocess.run(["pg_dump", "-Fc", "--no-owner", "--no-acl", "-f", raw, uri], capture_output=True, text=True, env=env, timeout=600)
    if r.returncode != 0:
        print("pg_dump failed:", r.stderr.replace(uri, "<uri>")[-400:], file=sys.stderr)
        if reporting:
            report(a.report_url, a.report_token_file, {"ok": False})
        return 1
    try:
        lr = subprocess.run(["pg_restore", "-l", raw], capture_output=True, text=True, env=env)
        tables = sum(1 for l in lr.stdout.splitlines() if " TABLE DATA " in l)
        # A dump that cannot be listed, or holds far fewer tables than the schema, is not a backup.
        min_tables = int(_env("A30_BACKUP_MIN_TABLES", "30") or "30")
        if lr.returncode != 0 or tables < min_tables:
            print(f"dump rejected: pg_restore rc={lr.returncode}, {tables} table data entries (< {min_tables})", file=sys.stderr)
            if reporting:
                report(a.report_url, a.report_token_file, {"ok": False})
            return 1
        subprocess.run(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-in", raw, "-out", enc,
                        "-pass", "file:" + a.pass_file], check=True)
    finally:
        # never leave the unencrypted dump on disk, whatever happened above
        if os.path.exists(raw):
            os.remove(raw)
    sha = hashlib.sha256(open(enc, "rb").read()).hexdigest()
    print(json.dumps({"file": enc, "bytes": os.path.getsize(enc), "table_data_entries": tables, "sha256": sha}))
    if reporting:
        report(a.report_url, a.report_token_file, {"ok": True, "bytes": os.path.getsize(enc), "table_data_entries": tables, "sha256": sha})
    return 0


if __name__ == "__main__":
    sys.exit(main())
