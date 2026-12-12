"""Track (af): keep the message list pinned to the bottom while images load."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_anchor_helper_present():
    tsx = (WEB / "attachments" / "MessageAttachments.tsx").read_text(encoding="utf-8")
    assert "function anchorScrollIfNearBottom" in tsx
    assert 'closest(".conv-messages")' in tsx
    assert "box.scrollTop = box.scrollHeight" in tsx


def test_anchor_on_swap_and_decode():
    tsx = (WEB / "attachments" / "MessageAttachments.tsx").read_text(encoding="utf-8")
    # After the placeholder -> image swap paints.
    assert "requestAnimationFrame(() => anchorScrollIfNearBottom(linkRef.current))" in tsx
    # And when the image bytes finish decoding.
    assert "onLoad={(e) => anchorScrollIfNearBottom(e.currentTarget)}" in tsx
