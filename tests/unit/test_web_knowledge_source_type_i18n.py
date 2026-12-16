"""Knowledge search results must localize the source-type badge.

The badge rendered the raw API value ("document"/"memory") in English inside
the Arabic UI; the conversation screen already owns sourceDoc/sourceMemory
translation keys for exactly these two values.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "KnowledgeAndGovernanceScreens.tsx"


def test_source_type_badge_localized():
    src = SRC.read_text(encoding="utf-8") + (SRC.parent / "KnowledgeScreen.tsx").read_text(encoding="utf-8")
    assert "<Badge>{String(r.source_type)}</Badge>" not in src
    assert 't("sourceDoc")' in src and 't("sourceMemory")' in src
    # Unknown future types still render raw rather than breaking
    assert 'String(r.source_type)}</Badge>' in src
