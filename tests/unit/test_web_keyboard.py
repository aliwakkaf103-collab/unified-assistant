from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_confirm_dialog_traps_focus_and_escapes():
    s = (SRC / "components/ui.tsx").read_text()
    assert "useFocusTrap(open" in s and "onCancel" in s and 'aria-describedby="confirm-message"' in s


def test_drawer_traps_focus_and_labels_are_translated():
    s = (SRC / "components/chrome.tsx").read_text()
    assert "useFocusTrap(open" in s
    assert 'aria-label="Primary Navigation"' not in s and 't("navAria")' in s and 't("closeMenu")' in s


def test_skip_link_targets_focusable_main():
    a = (SRC / "App.tsx").read_text()
    assert 'href="#main-content"' in a and 'id="main-content" tabIndex={-1}' in a
    tr = (SRC / "i18n/translations.ts").read_text()
    for k in ("skipToContent:", "navAria:", "closeMenu:"):
        assert tr.count(k) == 2, k
    assert ".skip-link:focus" in (SRC / "styles/global.css").read_text()
