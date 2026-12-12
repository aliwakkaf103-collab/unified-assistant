"""P09 web guard: edit/history UI exists, uses the revise/history routes, strings in both locales."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "apps" / "web" / "src" / "screens" / "KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8")
TR = (ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")


def test_routes_and_keys():
    assert "/revise`" in SRC and "/history`" in SRC
    for key in ("memoryEdit", "memoryHistory", "memoryHideHistory", "memoryHistoryTitle", "memoryVersionCurrent", "memoryVersionOld", "memoryEditHint"):
        assert len(re.findall(rf"\b{key}:", TR)) == 2, key
        assert f't("{key}")' in SRC, key


def test_history_is_read_only():
    # history rows render text only: no inputs inside the history region
    start = SRC.index('aria-label={t("memoryHistoryTitle")}')
    end = SRC.index("</ol>", start)
    assert "<input" not in SRC[start:end] and "<textarea" not in SRC[start:end]
