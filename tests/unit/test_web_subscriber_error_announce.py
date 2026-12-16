from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src/subscriber"


def test_subscriber_error_text_is_announced():
    """Every My Space panel rendered load failures as bare red text that
    screen readers never announce; they are now role=alert."""
    files = list(SRC.glob("*.tsx"))
    assert files, "expected subscriber panels"
    offenders = []
    for f in files:
        s = f.read_text()
        if 'className="text-danger"' in s and 'className="text-danger" role="alert"' not in s:
            offenders.append(f.name)
    assert not offenders, offenders
