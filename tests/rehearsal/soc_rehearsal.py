"""M10 rehearsal: full SOC incident flow against a NON-production copy (CI runner, local Postgres).

Refuses any host that is not loopback. Creates a reviewer and an auditor in the seeded tenant, then:
detect -> incident -> propose (owner) -> self-approve refused -> auditor cannot approve or propose
-> reviewer approves -> owner executes. Prints one PASS/FAIL line per step; exit 1 on any FAIL.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT / pkg))

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
if (urlparse(BASE).hostname or "") not in {"127.0.0.1", "localhost"}:
    raise SystemExit("rehearsal runs on loopback only")

from app.db import db_session  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.security import hash_password  # noqa: E402

fails = 0


def step(name: str, ok: bool, detail: str = "") -> None:
    global fails
    fails += 0 if ok else 1
    print(f"{'PASS' if ok else 'FAIL'}: {name} {detail}".strip())


def call(method: str, path: str, token: str | None = None, body: dict | None = None):
    req = urllib.request.Request(BASE + "/api/v1" + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - loopback only
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def login(email: str, pw: str) -> str:
    s, j = call("POST", "/auth/session", body={"email": email, "password": pw})
    assert s == 200, (email, s)
    return j["data"]["access_token"]


now = utc_now()
with db_session() as conn:
    tid = conn.execute("SELECT t.id FROM tenants t JOIN tenant_memberships m ON m.tenant_id = t.id JOIN users u ON u.id = m.user_id WHERE u.email = 'owner@ai-platform.local'").fetchone()["id"]
with db_session(tenant_id=tid) as conn:
    for email, role in (("reviewer@rehearsal.local", "reviewer"), ("auditor@rehearsal.local", "auditor")):
        uid = str(uuid4())
        conn.execute("INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (uid, email, role, hash_password("Rehearse123!"), False if conn.dialect == "postgresql" else 0, "active", now, now))
        conn.execute("INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, ?, ?, ?)", (str(uuid4()), tid, uid, role, "active", now))

owner = login("owner@ai-platform.local", "Admin123!")
reviewer = login("reviewer@rehearsal.local", "Rehearse123!")
auditor = login("auditor@rehearsal.local", "Rehearse123!")

s, j = call("POST", "/soc/assets", owner, {"asset_type": "application", "identifier": "rehearsal.a30.local", "display_name": "Rehearsal", "authorization_proof": "CI rehearsal", "authorized_until": "2030-01-01T00:00:00Z"})
aid = j.get("data", {}).get("id"); step("asset registered", s == 201)
s, j = call("POST", "/soc/events", owner, {"asset_id": aid, "source": "api_gateway", "event_type": "auth_fail", "raw_summary": "Repeated invalid credentials from 10.0.0.5"})
step("event classified", s == 201 and "T1110" in str(j.get("data", {}).get("mitre_technique")), str(j.get("data", {}).get("mitre_technique")))
s, j = call("POST", "/soc/incidents", owner, {"asset_id": aid, "title": "Rehearsal brute force"}); iid = j.get("data", {}).get("id"); step("incident correlated", s == 201)
step("auditor can read incidents", call("GET", "/soc/incidents", auditor)[0] == 200)
step("auditor cannot propose", call("POST", f"/soc/incidents/{iid}/propose-response", auditor, {"action_type": "revoke_sessions", "target_ref": "s-1", "reason": "x"})[0] == 403)
s, j = call("POST", f"/soc/incidents/{iid}/propose-response", owner, {"action_type": "revoke_sessions", "target_ref": "s-1", "reason": "contain"})
rid, apid = j.get("data", {}).get("response_id"), j.get("data", {}).get("approval_id"); step("owner proposes", s == 201)
step("execute before approval refused", call("POST", f"/soc/responses/{rid}/execute", owner)[0] == 403)
step("proposer cannot self-approve", call("POST", f"/approvals/{apid}/decision", owner, {"decision": "approved", "reason": "self"})[0] == 403)
step("auditor cannot approve", call("POST", f"/approvals/{apid}/decision", auditor, {"decision": "approved", "reason": "x"})[0] == 403)
step("reviewer approves", call("POST", f"/approvals/{apid}/decision", reviewer, {"decision": "approved", "reason": "ok"})[0] == 200)
s, j = call("POST", f"/soc/responses/{rid}/execute", owner)
step("owner executes after approval", s == 200 and j.get("data", {}).get("status") == "executed")
s, j = call("POST", "/opportunities", owner, {"title": "Rehearsal idea", "criteria": [{"name": "demand", "score": 4}, {"name": "risk", "score": 1}]})
sid = j.get("data", {}).get("id"); step("opportunity sheet saved (PG)", s == 201)
step("opportunity sheet listed", any(i["id"] == sid for i in call("GET", "/opportunities", owner)[1].get("data", {}).get("items", [])))
step("opportunity sheet deleted", call("DELETE", f"/opportunities/{sid}", owner)[0] == 200)
# Embedded worker (A30_EMBEDDED_WORKER=true on the CI copy): readiness is not degraded and a task leaves 'pending'.
import os, time  # noqa: E401
if os.getenv("A30_EMBEDDED_WORKER_CHECK") == "1":
    with urllib.request.urlopen(BASE + "/api/v1/readyz", timeout=20) as r:  # noqa: S310 - loopback only
        rd = json.loads(r.read()).get("data", {})
    step("embedded worker heartbeat in readyz", "worker" not in rd.get("degraded", []), str(rd.get("degraded")))
    pid = call("GET", "/projects", owner)[1].get("data", {}).get("items", [{}])[0].get("id")
    s, j = call("POST", "/tasks", owner, {"project_id": pid, "title": "embedded worker check", "task_type": "general", "input": {"prompt": "say hi"}})
    tid = j.get("data", {}).get("id"); step("task created", s in (201, 202), str(s))
    seen = "pending"
    for _ in range(30):
        seen = call("GET", f"/tasks/{tid}", owner)[1].get("data", {}).get("status", "pending")
        if seen != "pending":
            break
        time.sleep(2)
    step("embedded worker picked the task up", seen != "pending", seen)
print(f"rehearsal done, failures={fails}")
sys.exit(1 if fails else 0)
