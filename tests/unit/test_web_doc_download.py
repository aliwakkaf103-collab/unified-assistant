"""Track (bl): document attachments on messages are downloadable."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TSX = (ROOT / "apps/web/src/attachments/MessageAttachments.tsx").read_text(encoding="utf-8")
CSS = (ROOT / "apps/web/src/styles/global.css").read_text(encoding="utf-8")


def test_doc_chip_with_attachment_id_is_a_download_button():
    assert "function DocAttachment({ att }" in TSX
    assert 'className="msg-attach-doc msg-attach-doc-btn"' in TSX
    assert "apiFetchBlob(`/chat/attachments/${encodeURIComponent(id)}`)" in TSX
    assert "a.download = name;" in TSX


def test_doc_chip_without_id_stays_static():
    # Grounding documents carry no chat attachment id: plain chip, no dead button.
    block = TSX.split("function DocAttachment({ att }", 1)[1].split("const download", 1)[0]
    assert 'if (!id) {' in block
    assert 'className="msg-attach-doc"' in block


def test_download_button_busy_guard_and_style():
    assert "if (busy) return;" in TSX
    assert "disabled={busy}" in TSX
    assert ".msg-attach-doc-btn" in CSS
