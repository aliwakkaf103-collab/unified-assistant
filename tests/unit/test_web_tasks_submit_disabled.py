from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_task_submits_disabled_until_input_filled():
    """Both task forms silently no-oped on an empty submit; the buttons are
    now disabled until there is something to send."""
    s = (SRC / "screens/CoreScreens.tsx").read_text()
    assert "disabled={!projectId || !prompt.trim()}" in s
    assert "disabled={!projectId || !manualTitle.trim()}" in s
