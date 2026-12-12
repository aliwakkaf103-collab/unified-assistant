"""Wire the ported Korona daily brief into the shared reply path and the worker.

Subscription and cancel are deterministic chat commands; on-demand asks build
the brief right away. Delivery runs from the worker cadence: per tenant, per
subscribed user, at their hh:mm (Damascus). Sections use the ported helpers
(weather, prayer, gold, occasions/holidays) and the user's own reminders;
calendar/mail sections stay off until those integrations are linked.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from jobs.brief import Brief

log = logging.getLogger("unified_brief")
TZ = ZoneInfo("Asia/Damascus")


class UnifiedBriefStore:
    """BriefStore interface bound to one (conn, tenant_id, user_id)."""

    def __init__(self, conn: Any, tenant_id: str, user_id: str):
        self.db = conn
        self.tenant_id = tenant_id
        self.user_id = user_id

    def _commit(self) -> None:
        commit = getattr(self.db, "commit", None)
        if callable(commit):
            commit()

    def set(self, chat_id: int, hhmm: str) -> None:
        self.db.execute("DELETE FROM user_briefs WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id))
        self.db.execute(
            "INSERT INTO user_briefs (tenant_id, user_id, hhmm, last_day) VALUES (?, ?, ?, '')",
            (self.tenant_id, self.user_id, hhmm),
        )
        self._commit()

    def remove(self, chat_id: int) -> bool:
        cur = self.db.execute("DELETE FROM user_briefs WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id))
        self._commit()
        return cur.rowcount > 0

    def all(self) -> list[tuple]:
        return [(self.user_id, r["hhmm"], r["last_day"]) for r in self.db.execute(
            "SELECT hhmm, last_day FROM user_briefs WHERE tenant_id = ? AND user_id = ?",
            (self.tenant_id, self.user_id),
        ).fetchall()]

    def mark(self, chat_id: int, day: str) -> None:
        self.db.execute(
            "UPDATE user_briefs SET last_day = ? WHERE tenant_id = ? AND user_id = ?",
            (day, self.tenant_id, self.user_id),
        )
        self._commit()

    def claim_day(self, hhmm: str, previous_day: str, day: str) -> bool:
        """Atomically reserve this occurrence before attempting delivery."""
        cur = self.db.execute(
            "UPDATE user_briefs SET last_day = ? WHERE tenant_id = ? AND user_id = ? AND hhmm = ? AND last_day = ?",
            (day, self.tenant_id, self.user_id, hhmm, previous_day),
        )
        return cur.rowcount == 1

    def release_day(self, hhmm: str, previous_day: str, day: str) -> None:
        self.db.execute(
            "UPDATE user_briefs SET last_day = ? WHERE tenant_id = ? AND user_id = ? AND hhmm = ? AND last_day = ?",
            (previous_day, self.tenant_id, self.user_id, hhmm, day),
        )


def _brief(conn: Any, tenant_id: str, user_id: str, *, weather=None, prayer=None, gold=None, occasions=None, holidays=None) -> Brief:
    from app.unified_reminders import UnifiedReminderStore

    store = UnifiedBriefStore(conn, tenant_id, user_id)
    return Brief(
        store,
        gold=gold,
        reminders_store=UnifiedReminderStore(conn, tenant_id, user_id),
        weather=weather,
        prayer=prayer,
        occasions=occasions,
        holidays=holidays,
    )


def try_answer(conn: Any, tenant_id: str, conversation_id: str, user_id: str | None, text: str) -> str | None:
    """Brief subscribe/cancel/on-demand reply, else None."""
    if not user_id:
        return None
    from helpers.prayer import Prayer
    from helpers.weather import Weather
    from jobs.gold import GoldSkill

    brief = _brief(conn, tenant_id, user_id, weather=Weather(), prayer=Prayer(), gold=GoldSkill())
    return asyncio.run(brief.try_handle(0, text))


def _send_factory():
    from app.telegram_channel import send_telegram_message

    async def _send(tenant_id: str, user_id: str, text: str) -> None:
        from uuid import uuid4

        from app.db import db_session, utc_now

        with db_session(tenant_id=tenant_id) as conn:
            link = conn.execute(
                "SELECT chat_id FROM telegram_links WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 1",
                (tenant_id, user_id),
            ).fetchone()
            if link:
                send_telegram_message(str(link["chat_id"]), text)
                return
            conn.execute(
                """
                INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at)
                VALUES (?, ?, ?, 'brief', ?, ?, ?, ?)
                """,
                (str(uuid4()), tenant_id, user_id, "ملخصك اليومي", text, "{}", utc_now()),
            )

    return _send


def deliver_due_briefs(send=None, *, weather=None, prayer=None, gold=None, occasions=None, holidays=None, clock=time.time) -> int:
    """One brief delivery pass over every subscribed tenant+user whose time has come."""
    from app.db import active_tenant_ids, db_session

    if send is None:
        send = _send_factory()
    stamp = datetime.fromtimestamp(clock(), TZ)
    day, hm = stamp.strftime("%Y-%m-%d"), stamp.strftime("%H:%M")
    sent = 0
    for tenant_id in active_tenant_ids():
        with db_session(tenant_id=tenant_id) as conn:
            rows = conn.execute(
                """SELECT user_id, hhmm, last_day FROM user_briefs
                   WHERE tenant_id = ? AND hhmm <= ? AND last_day < ? ORDER BY user_id""",
                (tenant_id, hm, day),
            ).fetchall()
        for row in rows:
            user_id, hhmm, previous_day = str(row["user_id"]), row["hhmm"], row["last_day"]
            claimed = False
            try:
                with db_session(tenant_id=tenant_id) as conn:
                    brief = _brief(conn, tenant_id, user_id, weather=weather, prayer=prayer, gold=gold, occasions=occasions, holidays=holidays)
                    text = asyncio.run(brief.build(0))
                    claimed = UnifiedBriefStore(conn, tenant_id, user_id).claim_day(hhmm, previous_day, day)
                if not claimed:
                    continue
                # Persist the reservation before network I/O so overlapping ticks
                # cannot send twice. A process crash at this point can miss this
                # day's brief; the next day remains eligible.
                asyncio.run(send(tenant_id, user_id, text))
                sent += 1
            except Exception:
                if claimed:
                    with db_session(tenant_id=tenant_id) as conn:
                        UnifiedBriefStore(conn, tenant_id, user_id).release_day(hhmm, previous_day, day)
                log.warning("brief delivery failed for tenant %s", tenant_id, exc_info=True)
    return sent
