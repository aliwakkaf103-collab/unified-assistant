"""Ported Korona tests (jobs)."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/jobs", "packages/persona", "packages/helpers"):
    if str(ROOT_DIR / pkg) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR / pkg))

import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

from jobs.brief import Brief, BriefStore
from helpers.holidays import TZ as HTZ
from helpers.holidays import Holidays
from helpers.occasions import Occasions

T0 = datetime(2026, 12, 11, 8, 5, tzinfo=ZoneInfo("Asia/Damascus")).timestamp()


class Occ:
    def __init__(self, out):
        self.out = out

    async def brief_line(self):
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


class Hol:
    def __init__(self, out):
        self.out = out

    async def brief_line(self):
        if isinstance(self.out, Exception):
            raise self.out
        return self.out


def mk(occ=None, hol=None):
    return Brief(BriefStore(), clock=lambda: T0, occasions=occ, holidays=hol)


def run(b):
    return asyncio.run(b.build(1))


def test_occasion_and_holiday_both_shown():
    out = run(mk(Occ("مناسبة اليوم (1 شوال 1447 هجري): عيد الفطر."), Hol("العطلة الرسمية الجاية: عيد الميلاد المجيد.")))
    assert "المناسبات والعطل" in out
    assert "مناسبة اليوم" in out
    assert "العطلة الرسمية الجاية" in out


def test_no_occasion_shows_holiday_only():
    out = run(mk(Occ(None), Hol("العطلة الرسمية الجاية: عيد الميلاد المجيد.")))
    assert "المناسبات والعطل" in out
    assert "العطلة الرسمية الجاية" in out
    assert "مناسبة اليوم" not in out


def test_partial_failure_keeps_other_line_and_says_so():
    out = run(mk(Occ(RuntimeError("x")), Hol("العطلة الرسمية الجاية: عيد الميلاد المجيد.")))
    assert "العطلة الرسمية الجاية" in out
    assert "ما قدرت أجيب هلق: مناسبة اليوم" in out


def test_full_failure_says_both_missing():
    out = run(mk(Occ(RuntimeError("x")), Hol(RuntimeError("y"))))
    assert "ما قدرت أجيب هلق: مناسبة اليوم، العطلة الجاية" in out


def test_absent_when_not_wired():
    out = run(mk())
    assert "المناسبات والعطل" not in out
    assert "ما قدرت أجيب" not in out


class _R:
    def __init__(self, payload, status=200):
        self.payload, self.status = payload, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(self.status)
        return self

    def json(self):
        return self.payload


class _C:
    def __init__(self, payload, status=200):
        self.r = _R(payload, status)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, **k):
        return self.r


EID = {"data": {"hijri": {"day": "01", "month": {"ar": "شوال"}, "year": "1447", "holidays": ["عيد الفطر"]}}}
PLAIN = {"data": {"hijri": {"day": "28", "month": {"ar": "جمادى الآخرة"}, "year": "1447", "holidays": []}}}
HOLS = [{"date": "2026-12-25", "localName": "عيد الميلاد المجيد"}]
NOW_H = lambda: datetime(2026, 12, 11, 10, 0, tzinfo=HTZ)  # noqa: E731
NOW_O = datetime(2026, 12, 11, 12, 0)


def test_occasions_brief_line():
    o = Occasions(client=_C(EID), now=lambda: NOW_O)
    line = asyncio.run(o.brief_line())
    assert "مناسبة اليوم" in line and "عيد الفطر" in line
    o2 = Occasions(client=_C(PLAIN), now=lambda: NOW_O)
    assert asyncio.run(o2.brief_line()) is None


def test_occasions_brief_line_raises_on_failure():
    o = Occasions(client=_C(EID, status=500), now=lambda: NOW_O)
    try:
        asyncio.run(o.brief_line())
        assert False
    except RuntimeError:
        pass


def test_holidays_brief_line():
    h = Holidays(client=_C(HOLS), now=NOW_H)
    line = asyncio.run(h.brief_line())
    assert "عيد الميلاد المجيد" in line and "بعد 14 يوم" in line and "العطل الثابتة" in line


def test_holidays_brief_line_raises_on_failure():
    h = Holidays(client=_C(HOLS, status=500), now=NOW_H)
    try:
        asyncio.run(h.brief_line())
        assert False
    except RuntimeError:
        pass
