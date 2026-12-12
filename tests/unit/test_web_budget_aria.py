from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_budget_bar_is_a_labelled_progressbar_and_rtl_safe():
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    i = s.index("function BudgetBar")
    seg = s[i:i + 1200]
    assert 'role="progressbar"' in seg and "aria-valuenow" in seg and "aria-label={label}" in seg
    assert '<bdi dir="ltr">${limit}</bdi>' in seg
