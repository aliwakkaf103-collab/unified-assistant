"""Login heatmap weekday names and cell tooltips must be localized.

Weekday headers were hardcoded English ("Mon".."Sun") and tooltips carried raw
English "ok"/"failed" in the Arabic UI. Day names now come from
Intl.DateTimeFormat for the active locale; tooltip words reuse taskStepOk/Failed.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "admin" / "security" / "LoginHeatmapPanel.tsx"


def test_no_hardcoded_english_day_names():
    src = SRC.read_text(encoding="utf-8")
    assert '"Mon", "Tue"' not in src
    assert "Intl.DateTimeFormat" in src


def test_tooltip_localized():
    src = SRC.read_text(encoding="utf-8")
    assert " ok / " not in src
    assert 't("taskStepOk")' in src and 't("taskStepFailed")' in src
