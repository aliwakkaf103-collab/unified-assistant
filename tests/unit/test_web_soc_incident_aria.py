from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_incident_and_response_inputs_labelled():
    s = (SRC / "screens/SocSecurityScreen.tsx").read_text()
    for k in ("socIncidentTitleLabel", "socResponseActionLabel", "socResponseTarget", "socResponseReason"):
        assert f'aria-label={{t("{k}")}}' in s
