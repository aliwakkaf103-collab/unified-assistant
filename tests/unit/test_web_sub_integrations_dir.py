"""Integrations table cells need explicit text direction in the RTL UI.

Provider ids and OAuth scope lists are Latin-only (dir=ltr); the connection
name is user-supplied and may be Arabic (dir=auto).
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberIntegrationsPage.tsx"


def test_cell_directions():
    src = SRC.read_text(encoding="utf-8")
    assert 'dir="ltr">{String(item.provider' in src
    assert 'dir="auto">{String(item.name' in src
    assert 'dir="ltr"' in src and "item.scopes" in src
