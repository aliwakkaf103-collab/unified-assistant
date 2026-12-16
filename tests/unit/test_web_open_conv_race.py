from pathlib import Path

TSX = (Path(__file__).resolve().parents[2] / "apps/web/src/screens/ConversationsScreen.tsx").read_text(encoding="utf-8")


def _fn(name, end):
    return TSX.split(f"async function {name}(", 1)[1].split(end, 1)[0]


def test_open_conversation_ignores_stale_responses():
    body = _fn("openConversation", "// Retry after a failed message load")
    assert "const seq = ++openSeqRef.current;" in body
    # guarded after the await and in the catch, before any state is written
    assert body.index("await loadMessages(id)") < body.index("if (seq !== openSeqRef.current) return;") < body.index("setMessages(loaded)")
    catch = body.split("catch (err) {", 1)[1]
    assert catch.index("if (seq !== openSeqRef.current) return;") < catch.index("setMessages([])")


def test_retry_messages_ignores_stale_responses():
    body = _fn("retryMessages", "// A specific conversation was chosen elsewhere")
    assert "++openSeqRef.current" in body
    assert body.count("if (seq !== openSeqRef.current) return;") == 2
