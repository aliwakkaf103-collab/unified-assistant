"""Contract: every audit action the API records has a label in the web audit explorer.

The audit explorer maps `action` strings to display text in
`apps/web/src/i18n/auditLabels.ts` (ACTIONS). An action without a row there
used to fall back to the raw key in the UI; this test fails instead, so the
AR/EN label lands with the action.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
API_APP = ROOT / "apps/api/app"
AUDIT_LABELS = ROOT / "apps/web/src/i18n/auditLabels.ts"

ACTION_ARG = re.compile(r'action="([^"]+)"')
ROW = re.compile(r'^\s{2}"([^"]+)":\s*\{\s*ar:\s*"([^"]+)",\s*en:\s*"([^"]+)"\s*\}', re.M)


def api_actions() -> set[str]:
    actions: set[str] = set()
    for path in sorted(API_APP.rglob("*.py")):
        actions.update(ACTION_ARG.findall(path.read_text(encoding="utf-8")))
    return actions


def labeled_actions() -> dict[str, tuple[str, str]]:
    text = AUDIT_LABELS.read_text(encoding="utf-8")
    return {key: (ar, en) for key, ar, en in ROW.findall(text)}


def test_every_api_audit_action_has_a_label() -> None:
    missing = sorted(api_actions() - set(labeled_actions()))
    assert not missing, f"audit actions without an auditLabels.ts row: {missing}"


def test_labels_have_nonempty_ar_and_en() -> None:
    labels = labeled_actions()
    assert labels, "no audit labels parsed - check the ROW regex against auditLabels.ts"
    empty = sorted(k for k, (ar, en) in labels.items() if not ar.strip() or not en.strip())
    assert not empty, f"audit labels with empty ar/en text: {empty}"
