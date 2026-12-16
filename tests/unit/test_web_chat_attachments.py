"""Multimodal B: chat attachments UI structure tests (image + document attach)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_attach_api_uses_lead_contract_endpoints():
    api = (WEB / "attachments" / "attachmentsApi.ts").read_text()
    # Lead's track B/C contract: chat images via the chat-specific endpoint.
    assert '"/chat/attachments"' in api
    assert "data_base64" in api
    # Documents keep the existing pipeline.
    assert '"/documents/upload"' in api
    assert "content_base64" in api
    # Caps mirrored from the contract.
    assert "MAX_IMAGE_BYTES = 4 * 1024 * 1024" in api
    assert "MAX_IMAGE_EDGE = 1600" in api
    assert "MAX_IMAGES_PER_MESSAGE = 4" in api


def test_message_attachments_are_reference_only_never_inline():
    api = (WEB / "attachments" / "attachmentsApi.ts").read_text()
    builder = api.split("export function buildMessageAttachments", 1)[1]
    # Contract: images {type:"image", attachment_id,...}; docs {type:"document", document_id,...}.
    assert '"image"' in builder and "attachment_id" in builder
    assert '"document"' in builder and "document_id" in builder
    assert "data_base64" not in builder, "message attachments must never carry inline base64"


def test_images_downscaled_client_side():
    api = (WEB / "attachments" / "attachmentsApi.ts").read_text()
    assert "downscaleImage" in api
    assert "createImageBitmap" in api
    assert "toBlob" in api


def test_attach_ui_components_exist_and_localize():
    button = (WEB / "attachments" / "AttachButton.tsx").read_text()
    chips = (WEB / "attachments" / "AttachmentChips.tsx").read_text()
    view = (WEB / "attachments" / "MessageAttachments.tsx").read_text()
    assert 'type="file"' in button and "ATTACH_ACCEPT" in button
    assert "onRemove" in chips and "attach-chip" in chips
    # Thread rendering fetches image bytes authenticated, with a chip fallback.
    assert "apiFetchBlob" in view and "revokeObjectURL" in view


def test_chat_screen_wires_attach_flow():
    screen = (WEB / "screens" / "ConversationsScreen.tsx").read_text()
    assert "AttachButton" in screen and "AttachmentChips" in screen
    assert "MessageAttachments" in screen
    assert "buildMessageAttachments(readyAtts)" in screen
    # Send stays blocked while uploads are in flight.
    assert '"uploading"' in screen
    # Attachment-only message gets a caption fallback (content min_length 1).
    assert "readyAtts[0]?.filename" in screen


def test_translations_cover_attachment_keys_in_both_langs():
    translations = (WEB / "i18n" / "translations.ts").read_text()
    for key in (
        "attachFile",
        "attachmentUploading",
        "attachmentFailed",
        "attachmentUnsupported",
        "attachmentTooManyImages",
        "attachmentDoc",
        "removeAttachment",
    ):
        assert translations.count(f"{key}:") == 2, key
