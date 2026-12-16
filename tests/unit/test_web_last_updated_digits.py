from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_last_updated_time_uses_arabic_digits_in_arabic_ui():
    """Every other dashboard number localizes digits; the header clock did not."""
    s = (SRC / "App.tsx").read_text()
    assert "localizeDigitsText(" in s
    core = (SRC / "screens/digits.ts").read_text()
    assert "export function localizeDigitsText" in core
