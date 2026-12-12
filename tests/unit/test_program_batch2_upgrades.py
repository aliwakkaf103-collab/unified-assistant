"""Program batch 2: upgrades to the Telegram channel and chat tools."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import chat_actions as ca  # noqa: E402
from app import telegram_channel as tg  # noqa: E402


def test_split_message_keeps_every_part_under_the_limit_and_the_tail():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(300))
    parts = tg.split_message(text, limit=4000)
    assert 1 < len(parts) <= 5
    assert all(len(p) <= 4000 for p in parts)
    assert "line 299" in parts[-1] or len(parts) == 5
    assert tg.split_message("short") == ["short"]
    assert tg.split_message("") == [""]


def test_split_message_without_breaks_still_cuts():
    parts = tg.split_message("a" * 9000, limit=4000)
    assert [len(p) for p in parts] == [4000, 4000, 1000]


def test_split_message_caps_the_part_count():
    assert len(tg.split_message("b " * 40000, limit=4000, max_parts=3)) == 3


def test_is_arabic():
    assert tg.is_arabic("أضف مهمة: اتصل بالسباك")
    assert not tg.is_arabic("add a task")
    assert not tg.is_arabic("123 !!!")
    assert tg.is_arabic("خلي الtorch يشتغل") is True


def test_format_result_lists_are_one_line_per_item():
    out = ca.format_result([{"id": "1", "name": "Ali", "status": "ok"}, {"id": "2", "title": "Plan", "priority": 2}])
    assert out.splitlines() == ["- Ali (status ok)", "- Plan (priority 2)"]


def test_format_result_truncates_rows_and_text():
    rows = [{"name": f"n{i}"} for i in range(20)]
    out = ca.format_result(rows)
    assert out.endswith("(+8 more)") and out.count("\n") == 12
    assert ca.format_result([]) == "nothing found"
    assert len(ca.format_result({"k": "v" * 5000})) <= 1200
    assert ca.format_result({"a": 1}) == '{"a": 1}'


def test_task_statuses_constant():
    assert "pending" in ca.TASK_STATUSES and "bogus" not in ca.TASK_STATUSES
