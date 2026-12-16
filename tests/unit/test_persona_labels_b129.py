"""B129: persona labels are single-sourced constants; prompts never hardcode a name.

The owner/non-owner name in every prompt comes from users.display_name (B061);
source only carries the neutral fallback labels, each defined exactly once in
apps/api/app/conversations_api.py (split out of main.py 2026-12-06). If someone re-hardcodes a name into the chat template
(dropping {who}) or inlines a label literal, these tests fail.
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

MAIN_PY = ROOT / "apps" / "api" / "app" / "conversations_api.py"


class TestPersonaLabelsB129(unittest.TestCase):
    def test_chat_template_keeps_the_who_placeholder(self) -> None:
        from app.conversations_api import _CHAT_SYSTEM_PROMPT_TEMPLATE

        self.assertIn("{who}", _CHAT_SYSTEM_PROMPT_TEMPLATE)

    def test_extraction_prompt_keeps_the_who_placeholder(self) -> None:
        from app.conversations_api import _MEMORY_EXTRACTION_PROMPT

        self.assertIn("__WHO__", _MEMORY_EXTRACTION_PROMPT)

    def test_fallbacks_come_from_the_constants(self) -> None:
        from app.conversations_api import (
            NON_OWNER_FALLBACK_LABEL,
            OWNER_FALLBACK_LABEL,
            _chat_system_prompt,
        )

        self.assertIn(OWNER_FALLBACK_LABEL, _chat_system_prompt(True, ""))
        self.assertIn(NON_OWNER_FALLBACK_LABEL, _chat_system_prompt(False, ""))
        named = _chat_system_prompt(True, "ليث")
        self.assertIn("ليث", named)
        self.assertNotIn(OWNER_FALLBACK_LABEL, named)

    def test_labels_are_defined_exactly_once_in_source(self) -> None:
        from app.conversations_api import NON_OWNER_FALLBACK_LABEL, OWNER_FALLBACK_LABEL

        source = MAIN_PY.read_text(encoding="utf-8")
        for label in (OWNER_FALLBACK_LABEL, NON_OWNER_FALLBACK_LABEL):
            occurrences = len(re.findall(re.escape(f'"{label}"'), source))
            self.assertEqual(
                1, occurrences,
                f'"{label}" must live only in its B129 constant; inline the constant, not the literal',
            )


if __name__ == "__main__":
    unittest.main()
