"""Agent state badges (summary chips and table cells) must be localized.

Raw states (running, paused, ...) rendered in English inside the Arabic UI;
they now map through SUB_AGENT_STATE_KEYS with a raw fallback for new states.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberAgentsList.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"

KEYS = ["Running", "Active", "Failed", "Error", "Stopped", "Paused", "Created", "Starting"]


def test_badges_use_state_key_map():
    src = SRC.read_text(encoding="utf-8")
    assert src.count("SUB_AGENT_STATE_KEYS[") >= 3
    assert "{state}: {count}" not in src


def test_state_keys_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in KEYS:
        assert len(re.findall(rf"\bsubAgentState{k}:", t)) == 2, k
