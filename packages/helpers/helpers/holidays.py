"""Syrian public holidays from Nager.Date (free, keyless; probed live Dec 11: SY is supported and returns Arabic
local names). «متى العطلة الجاية» answers with the next one and the days left, «العطل الرسمية الجاية» with the next
five. Honest scope: the feed lists the fixed-date holidays only, so the moving Islamic feasts are not in it and the
answer says where to ask for them (the occasion countdown). The model never invents a date."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

log = logging.getLogger("holidays")
TZ = ZoneInfo("Asia/Damascus")
LIST_ASK = re.compile(r"^(?:[\s\S]*?\s)?(?:العطل|عطل)\s+(?:الرسمية|الرسميه)(?:\s+(?:الجاية|الجاي|القادمة|الجايه))?\s*[؟?]*$")
NEXT_ASK = re.compile(r"^(?:[\s\S]*?\s)?(?:متى|امتى|إمتى|شو|قديش\s+ضل\s+ل)\s+(?:هي\s+)?(?:العطلة|العطله|العطلة\s+الرسمية)\s+(?:الجاية|الجاي|القادمة|الجايه|الرسمية\s+الجاية)\s*[؟?]*$")
ASK = re.compile(f"(?:{LIST_ASK.pattern})|(?:{NEXT_ASK.pattern})")
API = "https://date.nager.at/api/v3/NextPublicHolidays/SY"
UA = "unified-assistant/1.0 (https://github.com/aliwakkaf103-collab/unified-assistant)"
_FAIL = "خدمة العطل الرسمية ما جاوبت هلق، جرّب بعد شوي وبجيبك التواريخ الحقيقية."
AR_MONTHS = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول"]
WEEKDAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
_NOTE = "ملاحظة: القائمة للعطل الثابتة بس، أعياد المسلمين مواعيدها بتتغير فاسأل «متى عيد الفطر»."


def _when(d: date, today: date) -> str:
    n = (d - today).days
    rel = "اليوم" if n == 0 else ("بكرا" if n == 1 else ("بعد بكرا" if n == 2 else f"بعد {n} يوم"))
    return f"{WEEKDAYS[d.weekday()]} {d.day} {AR_MONTHS[d.month - 1]} {d.year} ({rel})"


class Holidays:
    def __init__(self, client: httpx.AsyncClient | None = None, now=None):
        self._client = client
        self._now = now or (lambda: datetime.now(TZ))

    async def _rows(self, today: date) -> list[tuple[date, str]]:
        async with (self._client or httpx.AsyncClient(timeout=10.0, headers={"User-Agent": UA})) as c:
            r = await c.get(API)
        r.raise_for_status()
        items = r.json()
        if not isinstance(items, list):
            raise ValueError("unexpected holiday feed")
        grouped: dict[date, set[str]] = {}
        for item in items:
            if not isinstance(item, dict) or item.get("countryCode", "SY") != "SY":
                raise ValueError("unexpected holiday entry")
            d = date.fromisoformat(item["date"])
            name = (item.get("localName") or item.get("name") or "").strip()
            if not name:
                raise ValueError("missing holiday name")
            if d >= today:
                grouped.setdefault(d, set()).add(name)
        return [(d, " و".join(sorted(names))) for d, names in sorted(grouped.items())]

    async def brief_line(self) -> str:
        today = self._now().date()
        rows = await self._rows(today)
        if not rows:
            return "ما في عطل رسمية جاية بالخدمة هلق."
        d, n = rows[0]
        return f"العطلة الرسمية الجاية: {n} يوم {_when(d, today)} (العطل الثابتة بس)."

    async def answer(self, text: str) -> str:
        want_list = bool(LIST_ASK.match(text.strip()))
        today = self._now().date()
        try:
            rows = await self._rows(today)
        except Exception as e:
            log.warning("holidays fetch failed: %s", type(e).__name__)
            return _FAIL
        if not rows:
            return "ما لقيت عطل رسمية جاية بالخدمة هلق."
        if not want_list:
            d, n = rows[0]
            return f"العطلة الرسمية الجاية: {n} يوم {_when(d, today)}. {_NOTE}"
        lines = [f"- {_when(d, today)}: {n}" for d, n in rows[:5]]
        return "العطل الرسمية الجاية بسوريا:\n" + "\n".join(lines) + "\n" + _NOTE


class HolidaysSkill:
    def __init__(self, h: Holidays | None = None):
        self.h = h or Holidays()

    async def try_handle(self, chat_id: int, text: str) -> str | None:
        from persona.arabizi import candidates as _ar_cands
        work = text.strip()
        if not ASK.match(work):
            work = next((v for v in _ar_cands(work) if ASK.match(v)), None)
            if work is None:
                return None
        return await self.h.answer(work)
