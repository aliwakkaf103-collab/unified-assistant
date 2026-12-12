"""Track (ai): parked-draft indicator on conversation rows."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_indicator_wiring_present():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert "draftsVersion" in tsx
    assert "conv-draft-prefix" in tsx
    assert 't("draftPrefix")' in tsx
    assert "readDraft(id)" in tsx


def test_rows_rerender_on_draft_change():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert tsx.count("setDraftsVersion((v) => v + 1)") == 2  # swapDraft + clearDraft


def test_i18n_key_present():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    assert t.count("draftPrefix:") == 2, "draftPrefix must exist in both ar and en blocks"
