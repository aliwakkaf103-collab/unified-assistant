from pathlib import Path

CORE = (Path(__file__).resolve().parents[2] / "apps/web/src/screens/CoreScreens.tsx").read_text(encoding="utf-8")


def test_task_cancel_failure_is_caught_and_shown():
    block = CORE.split("`/tasks/${target}/cancel`", 1)
    assert len(block) == 2, "cancel call must use the captured target"
    before = block[0].rsplit("try {", 1)[-1]
    after = block[1].split("await onReload();", 1)[0]
    assert "catch (err)" in after and "setError(friendlyError(err))" in after
    assert "setCancelTarget(null)" in CORE.split("`/tasks/${target}/cancel`", 1)[0].rsplit("onConfirm", 1)[-1]


def test_list_reloads_even_when_cancel_fails():
    # A 409 (already finished) means the list is stale; reload either way.
    tail = CORE.split("`/tasks/${target}/cancel`", 1)[1]
    assert tail.index("catch (err)") < tail.index("await onReload();")
