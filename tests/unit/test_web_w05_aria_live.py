"""W05: toasts/banners and chat replies announce through explicit live regions."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_banner_is_explicit_live_region():
    ui = (WEB / "components" / "ui.tsx").read_text(encoding="utf-8")
    assert 'aria-live={tone === "error" ? "assertive" : "polite"}' in ui
    assert 'aria-atomic="true"' in ui
    assert 'role={tone === "error" ? "alert" : "status"}' in ui


def test_chat_log_announces_only_new_replies():
    tsx = (WEB / "screens" / "ConversationsScreen.tsx").read_text(encoding="utf-8")
    assert 'aria-atomic="false" aria-relevant="additions"' in tsx
