from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_event_form_labelled_and_localized_placeholder():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    assert 'placeholder="event_type"' not in s
    for k in ("socEventAssetLabel", "socEventTypeLabel", "socEventSummary"):
        assert f'aria-label={{t("{k}")}}' in s
