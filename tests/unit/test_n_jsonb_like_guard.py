"""Guard: Postgres has no `jsonb LIKE text`. App SQL must CAST jsonb columns to TEXT first."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "apps" / "api" / "app"
# jsonb columns known from migrations that are matched with LIKE in app code
JSONB_COLS = ("payload", "scopes")
BARE = re.compile(r"(?<![\w.(])(?:\w+\.)?(%s)\s+(?:NOT\s+)?I?LIKE\b" % "|".join(JSONB_COLS), re.I)


def _offenders():
    out = []
    for p in APP.rglob("*.py"):
        if "tests" in p.parts or "__pycache__" in p.parts:
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if BARE.search(line):
                out.append(f"{p.relative_to(APP)}:{i}: {line.strip()[:120]}")
    return out


def test_no_bare_like_on_jsonb_columns():
    bad = _offenders()
    assert not bad, "Use CAST(col AS TEXT) LIKE ? on jsonb columns:\n" + "\n".join(bad)


def test_guard_pattern_detects_bare_and_allows_cast():
    assert BARE.search("WHERE x = ? AND payload LIKE ?")
    assert BARE.search("AND ot.scopes LIKE ?")
    assert not BARE.search("AND CAST(payload AS TEXT) LIKE ?")
    assert not BARE.search("AND CAST(ot.scopes AS TEXT) LIKE ?")
    assert not BARE.search("AND action LIKE ?")
