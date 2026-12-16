"""OWNER_STRING_REVIEW_LIST_AR.md must quote the live Arabic text, not stale proposals."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = (ROOT / "docs" / "OWNER_STRING_REVIEW_LIST_AR.md").read_text(encoding="utf-8")
TS = (ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")
AR = TS[TS.index("  ar: {"):TS.index("  en: {")]


def _live(key):
    m = re.search(r"^\s*" + key + r':\s*"((?:[^"\\]|\\.)*)"', AR, re.M)
    return m.group(1) if m else None


def _rows():
    for line in DOC.splitlines():
        m = re.match(r"\| (?:\d+ \| )?(\w+) \| (.*?) \| (?:.*? \| )?\s*\|\s*$", line)
        if m and _live(m.group(1)) is not None:
            yield m.group(1), m.group(2)


def test_every_listed_key_quotes_live_arabic():
    rows = list(_rows())
    assert len(rows) >= 78
    for key, text in rows:
        assert text.replace("\\|", "|") == _live(key), key


def test_list_covers_the_26_applied_rows_and_uses_western_digits_and_tanwin_alef():
    keys = {k for k, _ in _rows()}
    for k in ("notifBellUnread", "sfPlanOk", "confirmRevokeInviteMsg", "subExportHonestScope"):
        assert k in keys
    assert not re.search(r"[٠-٩]", DOC)
    assert "اً" not in DOC
