"""Program batch 1: chat catalog growth and the local tools (time, calculator, date difference)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
import yaml

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app import chat_actions as ca  # noqa: E402


def test_every_catalog_op_maps_to_a_real_documented_route():
    paths = yaml.safe_load((ROOT_DIR / "openapi.yaml").read_text())["paths"]
    for name, (method, path, _hint, _confirm) in ca.API_OPS.items():
        # Path parameter names differ in the spec, so compare by shape.
        shape = re.sub(r"{\w+}", "{}", "/api/v1" + path)
        spec = {re.sub(r"{\w+}", "{}", k): v for k, v in paths.items()}
        assert shape in spec, f"{name}: {path} is not in openapi.yaml"
        assert method.lower() in spec[shape], f"{name}: {method} not allowed on {path}"


def test_catalog_has_the_batch1_ops_and_destructive_ones_confirm():
    for op in ("usage.get", "usage.outlook", "tasks.timeline", "tasks.comment", "devices.list", "audit.verify", "me.get"):
        assert op in ca.API_OPS
    for name, (method, _p, _h, confirm) in ca.API_OPS.items():
        if method == "DELETE":
            assert confirm, f"{name} deletes and must ask first"


@pytest.mark.parametrize(
    "expr,expected",
    [("1+2*3", "7"), ("(12+8)*3.5/2", "35.0"), ("-4+10", "6"), ("7//2", "3"), ("7%4", "3"), ("2**10", "1024")],
)
def test_calc_exact(expr, expected):
    assert ca._local_tool("math.calc", {"expr": expr}).endswith("= " + expected)


@pytest.mark.parametrize("expr", ["__import__('os')", "open('x')", "1+", "abs(-1)", "2**9999", "9**9**9", "a+1", "[1]", "True+1", "x" * 300, ""])
def test_calc_refuses_anything_but_arithmetic(expr):
    assert ca._local_tool("math.calc", {"expr": expr}).startswith("math.calc:")


def test_calc_division_by_zero_is_a_clean_message():
    assert "division by zero" in ca._local_tool("math.calc", {"expr": "1/0"})


def test_time_now_has_weekday_and_zone_and_rejects_bad_zone():
    out = ca._local_tool("time.now", {})
    assert re.match(r"\w+ \d{4}-\d{2}-\d{2} \d{2}:\d{2} \(Asia/Damascus\)", out)
    assert "Europe/London" in ca._local_tool("time.now", {"tz": "Europe/London"})
    assert "unknown time zone" in ca._local_tool("time.now", {"tz": "Mars/Base"})


def test_date_diff():
    assert ca._local_tool("date.diff", {"from": "2026-01-01", "to": "2026-01-31"}) == "30 days from 2026-01-01 to 2026-01-31"
    assert ca._local_tool("date.diff", {"from": "2026-02-01", "to": "2026-01-01"}).startswith("-31 days")
    assert "use a date like" in ca._local_tool("date.diff", {"from": "someday"})
    assert ca._local_tool("date.diff", {"from": "2026-01-01"}).endswith(" days from 2026-01-01 to " + ca._local_tool("time.now", {}).split()[1])


def test_local_tools_are_in_the_planner_prompt_and_valid():
    for t in ("time.now", "math.calc", "date.diff"):
        assert t in ca.TOOLS_PROMPT
        assert ca.valid({"tool": t, "args": {}})
