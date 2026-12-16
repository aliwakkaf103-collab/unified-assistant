"""The agents list autonomy column must render a meaningful localized label.

It rendered the raw integer level (1..5), meaningless to subscribers; levels
map to localized labels (backend AutonomyLevel L1_SUGGEST..L5_BOUNDED_AUTO)
with a raw fallback for out-of-range values.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberAgentsList.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_autonomy_uses_key_map():
    src = SRC.read_text(encoding="utf-8")
    assert "SUB_AUTONOMY_KEYS[String(item.autonomy_level" in src
    assert "<td>{String(item.autonomy_level ?? \"\")}</td>" not in src


def test_autonomy_keys_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in ["subAutonomyL1", "subAutonomyL2", "subAutonomyL3", "subAutonomyL4", "subAutonomyL5"]:
        assert len(re.findall(rf"\b{k}:", t)) == 2, k
