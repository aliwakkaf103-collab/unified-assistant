"""Failed-send bubble shows its attachments.

Found 2026-12-03: a message with attachments that fails to send parks a retryable
failed bubble, but the bubble rendered only the caption text - the attachments
were invisible even though retry resends them. The bubble now renders the same
MessageAttachments block a sent message uses (the files are already uploaded at
pick time, so previews and downloads work in the failed state too).
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_failed_bubble_renders_message_attachments() -> None:
    tsx = (SRC / "screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
    failed = tsx[tsx.index("{failedSend && ("):]
    failed = failed[:failed.index("</div>")]
    assert "<MessageAttachments attachments={failedSend.attachments} />" in failed
    # The attachment list is still what the retry resends.
    assert "postMessage(failedSend.text, failedSend.attachments" in tsx


def test_send_failure_hands_attachments_to_the_bubble() -> None:
    """On failure the composer chips clear (the failed bubble owns the
    attachments and retry resends them). The text moves into the bubble too, so
    the composer clears (no duplicate Send next to Retry) and Dismiss restores it."""
    tsx = (SRC / "screens/ConversationsScreen.tsx").read_text(encoding="utf-8")
    send = tsx[tsx.index("async function handleSend"):tsx.index("async function retryFailedSend")]
    fail_branch = send[send.index("setFailedSend({ text: body, attachments });"):send.index("} finally {")]
    assert "setPendingAtts([]);" in fail_branch
    assert "URL.revokeObjectURL" in fail_branch  # previews released with the chips
    assert 'setContent("");' in fail_branch  # the bubble owns the text; composer clears
    assert "if (text) {" in fail_branch  # attachment-only sends have no text to move
    assert "setContent(failedSend.text)" in tsx  # Dismiss gives the text back, nothing is lost
    # Chips only clear on the success and failure branches, never mid-upload.
    assert send.count("setPendingAtts([]);") == 2
