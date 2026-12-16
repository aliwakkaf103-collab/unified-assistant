"""The tasks table type column must localize known task types.

Raw snake_case types (conversation_search, memory_extraction, ...) rendered in
English inside the Arabic UI. Known types map through TASK_TYPE_KEYS; unknown
future types keep rendering raw.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "CoreScreens.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_type_badge_uses_key_map():
    src = SRC.read_text(encoding="utf-8")
    assert "TASK_TYPE_KEYS[String(tk.task_type)]" in src
    assert "<Badge>{String(tk.task_type)}</Badge>" not in src


def test_type_keys_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in ["taskTypeResearch", "taskTypeConversation", "taskTypeConversationSearch", "taskTypeConversationTitle", "taskTypeMemoryExtraction"]:
        assert len(re.findall(rf"\b{k}:", t)) == 2, k
