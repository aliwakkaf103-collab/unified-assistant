from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")


def _post_message_body():
    return TSX.split("async function postMessage(", 1)[1].split("async function retryFailedSend", 1)[0]


def test_refresh_failure_after_a_stored_message_is_not_a_failed_send():
    body = _post_message_body()
    post = body.index("/messages`, { method: \"POST\"")
    inner_try = body.index("try {", post)
    inner_catch = body.index("catch (err)", inner_try)
    outer_return_true = body.index("return true;", inner_catch)
    outer_catch = body.index("catch (err)", outer_return_true)
    # refresh runs in its own try/catch that does not return false...
    assert "return false" not in body[inner_try:inner_catch + 80]
    # ...and success is reported before the outer (send-failure) catch.
    assert outer_return_true < outer_catch
    assert body[inner_try:inner_catch].count("loadMessages(id)") == 1


def test_delete_failure_closes_the_dialog():
    handler = TSX.split("async function handleDelete()", 1)[1].split("const current =", 1)[0]
    catch = handler.split("catch (err)", 1)[1]
    assert "setConfirmDeleteId(null)" in catch and "setError(friendlyError(err))" in catch
