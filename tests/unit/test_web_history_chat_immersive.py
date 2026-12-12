from pathlib import Path

APP = (Path(__file__).resolve().parents[2] / "apps/web/src/App.tsx").read_text(encoding="utf-8")


def test_chat_opened_from_history_is_immersive_on_phones():
    """History hosts the same chat view. Without immersive mode the fixed tab
    bar covered the composer on phones."""
    assert 'const immersive = (screen === "conversations" || screen === "history") && convView === "chat";' in APP
