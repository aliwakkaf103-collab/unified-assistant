"""Per-user notes (ported from Korona extras.py): numbered notes with add/list/edit/delete/clear.

Everything is keyed per user; nothing is shared across users.
"""
from __future__ import annotations

import logging
import re
import sqlite3
import threading
import time
from pathlib import Path

from jobs.migrate import durable_connect, migrate, sql_step

log = logging.getLogger("notes")
FLAGS = re.S


def _db(path: str | Path) -> sqlite3.Connection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    return durable_connect(path)


# ---------------------------------------------------------------- notes
class NotesStore:
    MAX_NOTES = 500

    def __init__(self, path: str | Path = ":memory:"):
        self.db, self.lock = _db(path), threading.Lock()
        migrate(self.db, "notes", [(1, sql_step("CREATE TABLE IF NOT EXISTS notes(chat_id INTEGER, n INTEGER, text TEXT, ts REAL, PRIMARY KEY(chat_id, n))"))])

    def add(self, chat_id: int, text: str) -> int | None:
        with self.lock:
            cnt, top = self.db.execute("SELECT COUNT(*), COALESCE(MAX(n),0) FROM notes WHERE chat_id=?", (chat_id,)).fetchone()
            if cnt >= self.MAX_NOTES:
                return None
            self.db.execute("INSERT INTO notes VALUES(?,?,?,?)", (chat_id, top + 1, text[:2000], time.time()))
            self.db.commit()
            return top + 1

    def list(self, chat_id: int) -> list[tuple[int, str]]:
        return self.db.execute("SELECT n,text FROM notes WHERE chat_id=? ORDER BY n", (chat_id,)).fetchall()

    def delete(self, chat_id: int, n: int) -> bool:
        with self.lock:
            cur = self.db.execute("DELETE FROM notes WHERE chat_id=? AND n=?", (chat_id, n))
            self.db.commit()
            return cur.rowcount > 0

    def edit(self, chat_id: int, n: int, text: str) -> bool:
        with self.lock:
            cur = self.db.execute("UPDATE notes SET text=? WHERE chat_id=? AND n=?", (text[:2000], chat_id, n))
            self.db.commit()
            return cur.rowcount > 0

    def clear(self, chat_id: int) -> int:
        with self.lock:
            cur = self.db.execute("DELETE FROM notes WHERE chat_id=?", (chat_id,))
            self.db.commit()
            return cur.rowcount


_N_ADD = re.compile(r"^\s*(?:(?:سجل|سجّل|دون|دوّن|اكتب|ضيف|أضف|اضف|احفظ)\s+(?:لي\s+|لي)?)?ملاحظ[ةه]\s*[:：\-]\s*(.+)$|"
                    r"^\s*(?:سجل|سجّل|دون|دوّن|اكتب|ضيف|أضف|اضف|احفظ)\s+(?:لي\s+)?ملاحظ[ةه]\s+(.+)$", FLAGS)
_N_LIST = re.compile(r"^\s*(?:شو|ايش|إيش|وش|اعرض|اعرضلي|وري|ورجيني|عرض|اظهر)?\s*ملاحظاتي\s*[؟?]?\s*$")
_N_DEL = re.compile(r"^\s*(?:احذف|امسح|شيل|الغي|ألغي)\s+ملاحظ[ةه]\s*(?:رقم\s*)?(\d{1,4})\s*$")
_N_EDIT = re.compile(r"^\s*(?:عدل|عدّل|غير|غيّر|بدل)\s+ملاحظ[ةه]\s*(?:رقم\s*)?(\d{1,4})\s*[:：\-]\s*(.+)$", FLAGS)
_N_CLEAR = re.compile(r"^\s*(?:احذف|امسح|شيل)\s+(?:كل\s+)?ملاحظاتي\s*$")
_N_CONFIRM = re.compile(r"^\s*(?:أكد|اكد)\s+(?:حذف|مسح)\s+(?:كل\s+)?ملاحظاتي\s*$")


class NotesSkill:
    def __init__(self, store: NotesStore, clock=time.time):
        self.store, self.clock = store, clock
        self._pending: dict[int, float] = {}

    async def try_handle(self, chat_id: int, text: str) -> str | None:
        if len(text) > 4000:
            return None
        t = text.strip()
        if _N_CONFIRM.match(t):
            ts = self._pending.pop(chat_id, None)
            if ts is None or self.clock() - ts > 120:
                return "ما في طلب حذف كامل بانتظار التأكيد."
            return f"تمام، حذفت كل ملاحظاتك ({self.store.clear(chat_id)})."
        if _N_CLEAR.match(t):
            self._pending[chat_id] = self.clock()
            return "هيك بحذف كل ملاحظاتك وما بترجع. إذا متأكد اكتب «أكد حذف ملاحظاتي» خلال دقيقتين."
        m = _N_ADD.match(t)
        if m:
            body = (m.group(1) or m.group(2) or "").strip()
            n = self.store.add(chat_id, body) if body else None
            if n is None:
                return "ما قدرت أسجلها: إما فاضية أو ملاحظاتك وصلت الحد (500)."
            return f"سجلتها، ملاحظة رقم {n}."
        if _N_LIST.match(t):
            rows = self.store.list(chat_id)
            if not rows:
                return "ما عندك ملاحظات لسا. قلي «سجل ملاحظة: ...» وبسجلها."
            return "ملاحظاتك:\n" + "\n".join(f"{n}. {x}" for n, x in rows) + "\n\nللحذف: «احذف ملاحظة 2»، للتعديل: «عدل ملاحظة 2: ...»."
        m = _N_DEL.match(t)
        if m:
            n = int(m.group(1))
            return f"حذفت ملاحظة {n}." if self.store.delete(chat_id, n) else f"ما في ملاحظة رقم {n}."
        m = _N_EDIT.match(t)
        if m:
            n = int(m.group(1))
            return f"عدلت ملاحظة {n}." if self.store.edit(chat_id, n, m.group(2).strip()) else f"ما في ملاحظة رقم {n}."
        return None


