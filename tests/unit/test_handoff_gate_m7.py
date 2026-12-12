"""M7 slice 3: handoff gate (flag off by default, denial blocks with no retry)."""
import sys
import json
import sqlite3
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from worker import handoff_gate  # noqa: E402


def test_flag_off_by_default(monkeypatch):
    monkeypatch.delenv("A30_SUPERVISED_HANDOFF", raising=False)
    assert handoff_gate.check_step(task_type_agent="research", step={"handoff_to": "coding"}, visited={"research"}) is None


def test_denied_and_allowed(monkeypatch):
    monkeypatch.setenv("A30_SUPERVISED_HANDOFF", "true")
    assert handoff_gate.check_step(task_type_agent="research", step={"handoff_to": "coding"}, visited={"research"})["reason"] == "unauthorized"
    assert handoff_gate.check_step(task_type_agent="planning_coordination", step={"handoff_to": "research"}, visited={"planning_coordination"}) is None
    assert handoff_gate.check_step(task_type_agent="research", step={}, visited={"research"}) is None


def test_block_task_marks_blocked_notifies_telegram(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE tasks (id TEXT, tenant_id TEXT, status TEXT, error_detail TEXT, locked_by TEXT, lock_expires_at TEXT, updated_at TEXT)")
    conn.execute("CREATE TABLE telegram_links (tenant_id TEXT, user_id TEXT, chat_id TEXT, revoked_at TEXT)")
    conn.execute("INSERT INTO tasks VALUES ('t1','ten','running',NULL,'w1','x','x')")
    conn.execute("INSERT INTO telegram_links VALUES ('ten','u1','42',NULL)")
    sent, notes = [], []
    dec = {"allowed": False, "reason": "loop", "escalate": True, "from_agent": "a", "to_agent": "b"}
    ok = handoff_gate.block_task(conn, tenant_id="ten", task={"id": "t1", "created_by": "u1"}, worker_id="w1", decision=dec, now="n",
                                 notify=lambda *a, **k: notes.append(k), telegram=lambda c, t: sent.append((c, t)))
    row = conn.execute("SELECT status, error_detail FROM tasks").fetchone()
    assert ok and row["status"] == "blocked" and "handoff_denied" in row["error_detail"]
    assert notes and sent and sent[0][0] == "42"
    assert not handoff_gate.block_task(conn, tenant_id="ten", task={"id": "t1", "created_by": "u1"}, worker_id="other", decision=dec, now="n", notify=lambda *a, **k: None)
