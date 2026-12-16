"""Wire the ported Korona notes into the shared reply path (tenant-scoped store)."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from jobs.notes import NotesSkill

_skills: dict[tuple[str, str], NotesSkill] = {}


def _skill(tenant_id: str, user_id: str, conn: Any) -> NotesSkill:
    # One skill per user so the clear-all confirmation window survives across
    # messages and conversations (notes are per user, not per conversation).
    key = (tenant_id, user_id)
    if key not in _skills:
        _skills[key] = NotesSkill(UnifiedNotesStore(conn, tenant_id, user_id))
    else:
        # Always rebind to the current request's connection.
        _skills[key].store = UnifiedNotesStore(conn, tenant_id, user_id)
    return _skills[key]

class UnifiedNotesStore:
    """NotesStore interface bound to one (conn, tenant_id, user_id)."""

    MAX_NOTES = 500

    def __init__(self, conn: Any, tenant_id: str, user_id: str):
        self.db = conn
        self.tenant_id = tenant_id
        self.user_id = user_id

    def _commit(self) -> None:
        commit = getattr(self.db, "commit", None)
        if callable(commit):
            commit()

    def add(self, chat_id: int, text: str) -> int | None:
        row = self.db.execute(
            "SELECT COUNT(*) AS cnt, COALESCE(MAX(n), 0) AS top FROM user_notes WHERE tenant_id = ? AND user_id = ?",
            (self.tenant_id, self.user_id),
        ).fetchone()
        if int(row["cnt"]) >= self.MAX_NOTES:
            return None
        n = int(row["top"]) + 1
        self.db.execute(
            "INSERT INTO user_notes (tenant_id, user_id, n, text, ts) VALUES (?, ?, ?, ?, ?)",
            (self.tenant_id, self.user_id, n, text[:2000], time.time()),
        )
        self._commit()
        return n

    def list(self, chat_id: int) -> list[tuple[int, str]]:
        return [(int(r["n"]), str(r["text"])) for r in self.db.execute(
            "SELECT n, text FROM user_notes WHERE tenant_id = ? AND user_id = ? ORDER BY n",
            (self.tenant_id, self.user_id),
        ).fetchall()]

    def delete(self, chat_id: int, n: int) -> bool:
        cur = self.db.execute(
            "DELETE FROM user_notes WHERE tenant_id = ? AND user_id = ? AND n = ?",
            (self.tenant_id, self.user_id, n),
        )
        self._commit()
        return cur.rowcount > 0

    def edit(self, chat_id: int, n: int, text: str) -> bool:
        cur = self.db.execute(
            "UPDATE user_notes SET text = ? WHERE tenant_id = ? AND user_id = ? AND n = ?",
            (text[:2000], self.tenant_id, self.user_id, n),
        )
        self._commit()
        return cur.rowcount > 0

    def clear(self, chat_id: int) -> int:
        cur = self.db.execute("DELETE FROM user_notes WHERE tenant_id = ? AND user_id = ?", (self.tenant_id, self.user_id))
        self._commit()
        return cur.rowcount


def try_answer(conn: Any, tenant_id: str, conversation_id: str, user_id: str | None, text: str) -> str | None:
    """Notes reply when the message was a notes command, else None."""
    if not user_id:
        return None
    import hashlib

    chat_key = int(hashlib.sha256(str(user_id).encode()).hexdigest()[:8], 16)
    return asyncio.run(_skill(tenant_id, user_id, conn).try_handle(chat_key, text))
