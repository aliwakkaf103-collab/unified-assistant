"""Track (ar): a typing bubble appears in the thread while a send is in flight."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()
I18N = (ROOT / "apps/web/src/i18n/translations.ts").read_text()


def test_typing_bubble_rendered_while_sending():
    m = re.search(r"\{sending && \(([\s\S]*?)\n          \)\}", TSX)
    assert m, "no sending-gated typing bubble in the thread"
    block = m.group(1)
    assert 'role="status"' in block and 'aria-label={t("typingDots")}' in block
    assert 'className="typing-dots"' in block and 'aria-hidden="true"' in block


def test_typing_styles_and_translations():
    assert ".typing-dots span" in CSS
    assert "@keyframes typing-dot" in CSS
    assert I18N.count("typingDots:") == 2  # ar + en
