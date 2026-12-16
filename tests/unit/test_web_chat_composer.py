"""Polish K: composer textarea with Enter/Shift+Enter and auto-grow."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_composer_is_auto_growing_textarea_not_input():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "<textarea" in screen
    assert 'className="input conv-input"' in screen
    # The single-line <input> composer is gone from the composer form.
    form = screen.split('className="conv-composer">', 1)[1].split("</form>", 1)[0]
    assert "<input" not in form
    assert "composerRef" in screen
    assert "scrollHeight" in screen  # auto-grow
    # Empty content clears the inline height (wrapped-placeholder inflation).
    assert 'el.style.height = ""' in screen
    assert "122" in screen  # B015: growth cap 5 lines


def test_enter_sends_shift_enter_newline():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    # b6/composer-ime-enter: the plain-Enter check moved into the shared IME-safe helper.
    assert "isPlainEnterSubmit(e)" in screen
    helper = (WEB / "components" / "keys.ts").read_text()
    assert 'e.key !== "Enter" || e.shiftKey' in helper
    assert "preventDefault" in screen
    assert "requestSubmit" in screen


def test_send_still_disabled_when_empty_and_uploading():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert '!content.trim() && !pendingAtts.some((p) => p.status === "ready")' in screen
    assert 'pendingAtts.some((p) => p.status === "uploading")' in screen


def test_composer_hint_localized_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    assert translations.count("composerHint:") == 2


def test_conv_input_css_prevents_manual_resize():
    css = (WEB / "styles" / "global.css").read_text()
    assert ".conv-input" in css
    assert "resize: none" in css
    assert "max-height: 122px" in css  # B015: 5 lines
