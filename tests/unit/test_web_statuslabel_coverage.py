"""statusLabel maps every backend status the UI can render.

Found 2026-12-03: STATUS_KEYS in i18n/statusLabel.ts had no entries for
superseded / awaiting_approval / disabled / published / executed / archived /
draft, so memory items, skills, tasks and integrations in those states
rendered their raw English status string in the Arabic UI. The map now covers
them, with translation keys in both ar and en blocks.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"

EXPECTED = ["superseded", "awaiting_approval", "disabled", "published", "executed", "archived", "draft"]


def test_status_label_covers_backend_statuses():
    s = (SRC / "i18n/statusLabel.ts").read_text()
    for status in EXPECTED:
        assert re.search(rf'^\s+{status}: "', s, re.M), f"{status} missing from STATUS_KEYS"


def test_new_status_keys_translated_in_both_languages():
    tr = (SRC / "i18n/translations.ts").read_text()
    for key in ("statusSuperseded", "statusAwaitingApproval", "statusDisabled", "statusPublished", "statusExecuted", "statusArchived", "statusDraft"):
        assert tr.count(f"{key}:") == 2, f"{key} must exist in both ar and en blocks"
