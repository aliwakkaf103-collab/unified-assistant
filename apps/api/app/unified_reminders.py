"""Wire the ported Korona reminders into the shared reply path.

The ported `jobs.reminders.Reminders` logic is unchanged; this module binds it
to the unified tenant store (one row per tenant+user reminder) and to the
unified chat router for free-text time parsing. Deterministic paths (cancel,
list, snooze, intervals, bare-request guard) never touch a model; free-text
one-shots parse via the router with JSON validation, and any parse failure
falls through to normal chat. Delivery runs from the worker via `deliver_due`;
no reminder is ever created silently (the user always gets the confirmation
text the Reminders class returns).
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any
from uuid import uuid4

from jobs.reminders import CLAIM_HOLD_S, SNOOZE_WINDOW_S, Reminders

log = logging.getLogger("unified_reminders")


class UnifiedReminderStore:
    """ReminderStore interface bound to one (conn, tenant_id, user_id)."""

    def __init__(self, conn: Any, tenant_id: str, user_id: str):
        self.db = conn
        self.tenant_id = tenant_id
        self.user_id = user_id

    def _commit(self) -> None:
        commit = getattr(self.db, "commit", None)
        if callable(commit):
            commit()

    def add(self, chat_id: int, task: str, due_ts: float, repeat: str = "", ask: bool = False) -> str:
        from app.db import utc_now

        rid = uuid4().hex
        self.db.execute(
            "INSERT INTO user_reminders (id, tenant_id, user_id, task, due, repeat, ask, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, self.tenant_id, self.user_id, task, due_ts, repeat, int(ask), utc_now()),
        )
        self._commit()
        return rid

    def due(self, now_ts: float) -> list[tuple]:
        # Name-indexed: works on sqlite3.Row and psycopg dict_row (tuple(row)
        # yields column NAMES on dict_row - a PG-only bug the rehearsal caught).
        return [(str(r["id"]), r["user_id"], r["task"]) for r in self.db.execute(
            """SELECT id, user_id, task FROM user_reminders
               WHERE tenant_id = ? AND sent = 0 AND due <= ? AND (claimed = 0 OR claimed < ?) AND (next_retry = 0 OR next_retry <= ?)
               ORDER BY due""",
            (self.tenant_id, now_ts, now_ts - CLAIM_HOLD_S, now_ts),
        ).fetchall()]

    def claim(self, rid: Any, now_ts: float) -> bool:
        cur = self.db.execute(
            "UPDATE user_reminders SET claimed = ? WHERE id = ? AND tenant_id = ? AND sent = 0 AND (claimed = 0 OR claimed < ?)",
            (now_ts, rid, self.tenant_id, now_ts - CLAIM_HOLD_S),
        )
        self._commit()
        return cur.rowcount == 1

    def info(self, rid: Any) -> tuple:
        row = self.db.execute("SELECT repeat, ask, due FROM user_reminders WHERE id = ? AND tenant_id = ?", (rid, self.tenant_id)).fetchone()
        return (row["repeat"], row["ask"], row["due"])

    def reschedule(self, rid: Any, due_ts: float) -> None:
        self.db.execute(
            "UPDATE user_reminders SET due = ?, claimed = 0, fails = 0, next_retry = 0 WHERE id = ? AND tenant_id = ?",
            (due_ts, rid, self.tenant_id),
        )
        self._commit()

    def recurring(self, chat_id: int) -> list[tuple]:
        return [(str(r["id"]), r["task"], r["due"], r["repeat"]) for r in self.db.execute(
            "SELECT id, task, due, repeat FROM user_reminders WHERE tenant_id = ? AND user_id = ? AND sent = 0 AND repeat != '' ORDER BY due",
            (self.tenant_id, self.user_id),
        ).fetchall()]

    def cancel_recurring(self, chat_id: int) -> int:
        cur = self.db.execute(
            "UPDATE user_reminders SET sent = 1 WHERE tenant_id = ? AND user_id = ? AND sent = 0 AND repeat != ''",
            (self.tenant_id, self.user_id),
        )
        self._commit()
        return cur.rowcount

    def drop_chat(self, chat_id: int) -> int:
        cur = self.db.execute("DELETE FROM user_reminders WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id))
        self._commit()
        return cur.rowcount

    def note_fired(self, chat_id: int, task: str, ts: float) -> None:
        self.db.execute("DELETE FROM user_reminder_fired WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id))
        self.db.execute(
            "INSERT INTO user_reminder_fired (tenant_id, user_id, task, ts) VALUES (?, ?, ?, ?)",
            (self.tenant_id, self.user_id, task, ts),
        )
        self._commit()

    def last_fired(self, chat_id: int, now_ts: float, window: float = SNOOZE_WINDOW_S) -> str | None:
        row = self.db.execute(
            "SELECT task, ts FROM user_reminder_fired WHERE tenant_id = ? AND user_id = ?",
            (self.tenant_id, self.user_id),
        ).fetchone()
        if not row or now_ts - row["ts"] > window:
            return None
        return row["task"]

    def mark_sent(self, rid: Any) -> None:
        self.db.execute(
            "UPDATE user_reminders SET sent = 1, claimed = 0, fails = 0, next_retry = 0 WHERE id = ? AND tenant_id = ?",
            (rid, self.tenant_id),
        )
        self._commit()

    def note_failure(self, rid: Any, now_ts: float) -> float:
        from jobs.retry import backoff_seconds

        row = self.db.execute("SELECT fails FROM user_reminders WHERE id = ? AND tenant_id = ?", (rid, self.tenant_id)).fetchone()
        fails = int((row["fails"] if row else 0)) + 1
        hold = backoff_seconds(fails)
        self.db.execute(
            "UPDATE user_reminders SET fails = ?, next_retry = ?, claimed = 0 WHERE id = ? AND tenant_id = ?",
            (fails, now_ts + hold, rid),
        )
        self._commit()
        return hold

    def pending(self) -> list[tuple]:
        # Slot 1 is the chat key (0): the store is already bound to one user, and
        # the brief's 24h filter compares it against the build's chat_id (also 0).
        return [(r["id"], 0, r["task"], r["due"]) for r in self.db.execute(
            "SELECT id, task, due FROM user_reminders WHERE tenant_id = ? AND user_id = ? AND sent = 0 ORDER BY due",
            (self.tenant_id, self.user_id),
        ).fetchall()]


class _StructuredRouter:
    """complete_structured over the unified chat router: JSON out, validated."""

    async def complete_structured(self, messages, response_model, kind: str = "fast", **kw):
        from app.conversations_api import _get_chat_router
        from app.usage_purpose import tracked_generate

        resp, _profile, _reason = tracked_generate(
            _get_chat_router(), "chat_reply",
            messages=messages,
            task_type="conversation",
            complexity="low",
            remaining_budget_usd=0.5,
            json_mode=True,
        )
        text = str(resp.content).strip()
        m = re.search(r"\{.*\}", text, re.S)
        return response_model.model_validate_json(m.group(0) if m else text)


def try_answer(conn: Any, tenant_id: str, conversation_id: str, user_id: str | None, text: str) -> str | None:
    """Reminder confirmation when the message was a reminder request, else None."""
    if not user_id:
        return None
    import hashlib

    store = UnifiedReminderStore(conn, tenant_id, user_id)
    reminders = Reminders(store, _StructuredRouter(), clock=time.time)
    # Reminders are per user, not per conversation: a stable user key keeps
    # snooze/cancel state consistent across web and Telegram threads.
    chat_key = int(hashlib.sha256(str(user_id).encode()).hexdigest()[:8], 16)
    return asyncio.run(reminders.try_handle(chat_key, text))


def tenants_with_due(conn: Any, now_ts: float) -> list[str]:
    """Tenants that have at least one deliverable reminder right now."""
    return [str(r["tenant_id"]) for r in conn.execute(
        "SELECT DISTINCT tenant_id FROM user_reminders WHERE sent = 0 AND due <= ? AND (claimed = 0 OR claimed < ?) AND (next_retry = 0 OR next_retry <= ?)",
        (now_ts, now_ts - CLAIM_HOLD_S, now_ts),
    ).fetchall()]


def deliver_due_reminders(send) -> int:
    """One delivery pass over every tenant with due reminders.

    `send(tenant_id, user_id, text)` is an AWAITABLE performing the channel
    delivery (Telegram, etc.). Claim/idle-hold/backoff semantics come from the shared Reminders
    logic; a failed send is retried with growing hold, never in a tight loop.
    Runs inside each tenant's RLS scope via db_session(tenant_id=...).
    """
    from app.db import db_session

    delivered = 0
    with db_session() as conn:
        tenants = tenants_with_due(conn, time.time())
    for tenant_id in tenants:
        with db_session(tenant_id=tenant_id) as conn:
            user_ids = [str(r["user_id"]) for r in conn.execute(
                "SELECT DISTINCT user_id FROM user_reminders WHERE tenant_id = ? AND sent = 0 AND due <= ?",
                (tenant_id, time.time()),
            ).fetchall()]
            for user_id in user_ids:
                store = UnifiedReminderStore(conn, tenant_id, user_id)
                reminders = Reminders(store, None, clock=time.time)
                delivered += asyncio.run(reminders.deliver_due(lambda _chat, text, t=tenant_id, u=user_id: send(t, u, text)))
    return delivered
