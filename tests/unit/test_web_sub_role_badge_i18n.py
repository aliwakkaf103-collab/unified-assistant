"""Workspace membership role badges must be localized.

The profile panel rendered raw role values (owner/admin/member) in English;
they now go through SUB_ROLE_KEYS with a raw fallback for future roles.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberProfileSettings.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_role_badge_localized_with_fallback():
    src = SRC.read_text(encoding="utf-8")
    assert "SUB_ROLE_KEYS[m.role ?? \"\"]" in src
    assert "({m.role})" not in src


def test_role_keys_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in ["subRoleOwner", "subRoleAdmin", "subRoleMember"]:
        assert len(re.findall(rf"\b{k}:", t)) == 2, k
