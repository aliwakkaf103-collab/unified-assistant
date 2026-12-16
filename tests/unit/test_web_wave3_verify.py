from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_focus_trap_falls_back_to_main_when_opener_is_gone():
    s = (SRC / "components/focus.ts").read_text()
    assert 'getElementById("main-content")' in s and "document.contains(opener)" in s


def test_upload_failure_surfaces_a_localized_reason():
    s = (SRC / "screens/ConversationsScreen.tsx").read_text()
    assert 'err.message === "image_too_large"' in s and "friendlyError(err)" in s
    # the failure must not stay silent
    assert '.catch(() => updatePending(localId, { status: "error" }))' not in s
