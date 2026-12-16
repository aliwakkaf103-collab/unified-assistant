import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"
SCREENS = [p for p in (SRC / "screens").glob("*.tsx") if p.name != "AuthScreen.tsx"]  # AuthScreen has its own loading lock


def test_every_named_form_handler_is_guarded():
    for p in SCREENS:
        s = p.read_text()
        assert not re.search(r"onSubmit=\{(?!guardedSubmit|async)[A-Za-z]+\}", s), p.name
        assert "onSubmit={async" not in s, p.name


def test_guarded_keys_are_unique_per_file():
    for p in SCREENS:
        keys = re.findall(r'guardedSubmit\("([^"]+)"', p.read_text())
        assert len(keys) == len(set(keys)), p.name


def test_button_locks_during_async_click():
    s = (SRC / "components/ui.tsx").read_text()
    assert "lock.current" in s and "aria-busy" in s


def test_budget_form_validates_before_saving():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "parseBoundedAmount(daily" in s and "budgetDailyAboveMonthly" in s
    tr = (SRC / "i18n/translations.ts").read_text()
    assert tr.count("budgetInvalid:") == 2 and tr.count("budgetDailyAboveMonthly:") == 2
