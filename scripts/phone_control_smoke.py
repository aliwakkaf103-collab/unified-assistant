#!/usr/bin/env python3
"""Emulated-device smoke test for phone control against a deployed API.

Does exactly what the Android app does: pair with a one-time code, poll commands with the device token,
post results. No model calls. Cleans up by revoking the emulated device.

Usage: A30_API=https://host/api/v1 A30_EMAIL=... A30_PASSWORD=... python3 scripts/phone_control_smoke.py
Exit code 0 only if every step passed.
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = os.environ.get("A30_API", "http://localhost:8000/api/v1").rstrip("/")


def call(method, path, body=None, token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (compatible; A30-smoke/1.0)"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, None


results = []


def step(name, ok, detail=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))
    return ok


def main():
    email, pw = os.environ["A30_EMAIL"], os.environ["A30_PASSWORD"]
    c, d = call("POST", "/auth/session", {"email": email, "password": pw})
    if not step("owner login", c == 200, c):
        return 1
    tok = d["data"]["access_token"]
    c, d = call("GET", "/auth/me", token=tok)
    slug = (d or {}).get("data", {}).get("tenant_slug") or (d or {}).get("data", {}).get("tenant", {}).get("slug")
    if not slug:
        slug = os.environ.get("A30_TENANT_SLUG", "")
    step("tenant slug known", bool(slug), slug)
    c, d = call("POST", "/devices/enroll", {"platform": "android", "device_name": "smoke-emulated", "model": "emulator", "os_version": "11", "capabilities": {"notify": True}}, tok)
    if not step("enroll device", c == 201, c):
        return 1
    dev_id = d["data"]["id"]
    try:
        c, d = call("POST", f"/devices/{dev_id}/pairing-code", token=tok)
        step("pairing code", c == 201, c)
        code = d["data"]["code"]
        c, d = call("POST", "/devices/pair", {"tenant_slug": d["data"]["tenant_slug"], "code": code})
        step("device pairs with code", c == 200 and d["data"]["device_token"].startswith("dvt."), c)
        dvt = d["data"]["device_token"]
        c, _ = call("POST", "/devices/pair", {"tenant_slug": slug or "x", "code": code})
        step("code is single use", c == 400, c)
        c, _ = call("GET", "/devices", token=dvt)
        step("device token cannot use user routes", c in (401, 403), c)
        c, d = call("POST", f"/devices/{dev_id}/commands", {"kind": "device.notify", "payload": {"title": "Smoke", "text": "hello"}}, tok)
        step("queue device.notify", c == 201 and d["data"]["status"] == "queued", c)
        cmd = d["data"]["id"]
        c, d = call("POST", f"/devices/{dev_id}/commands", {"kind": "messages.send", "payload": {"to": "x", "text": "y"}}, tok)
        step("messages.send is approval-gated", c == 201 and d["data"]["status"] == "pending_approval", c)
        c, d = call("POST", f"/devices/{dev_id}/commands", {"kind": "shell.exec", "payload": {}}, tok)
        step("unknown kind refused", c == 400, c)
        c, d = call("GET", "/device/commands", token=dvt)
        items = d["data"]["items"] if c == 200 else []
        step("device polls only the queued safe command", c == 200 and [i["id"] for i in items] == [cmd], [i["kind"] for i in items])
        c, d = call("POST", f"/device/commands/{cmd}/result", {"status": "done", "result": {"shown": True}}, dvt)
        step("device posts result", c == 200, c)
        c, d = call("GET", f"/devices/{dev_id}/commands", token=tok)
        row = next((r for r in d["data"]["items"] if r["id"] == cmd), None) if c == 200 else None
        step("owner sees done", bool(row) and row["status"] == "done", row and row["status"])
    finally:
        c, _ = call("POST", f"/devices/{dev_id}/revoke", token=tok)
        step("revoke emulated device", c == 200, c)
        c, _ = call("GET", "/device/commands", token=dvt if "dvt" in locals() else "dvt.x.y")
        step("revoked token refused", c in (401, 403), c)
    print(f"{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
