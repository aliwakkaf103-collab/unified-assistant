"""Track (an): failed attachment chips get a retry button that re-runs the upload."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREEN = (ROOT / "apps/web/src/screens/ConversationsScreen.tsx").read_text()
CHIPS = (ROOT / "apps/web/src/attachments/AttachmentChips.tsx").read_text()
API = (ROOT / "apps/web/src/attachments/attachmentsApi.ts").read_text()


def test_error_chip_offers_retry():
    # Chips accept an onRetry prop and render a retry button on failed items.
    assert "onRetry?: (localId: string) => void" in CHIPS
    assert 'className="attach-retry"' in CHIPS
    # The screen keeps the original File and re-uploads it on retry.
    assert "function retryPending(localId: string)" in SCREEN
    assert "function uploadPending(p: PendingAttachment)" in SCREEN
    assert "onRetry={retryPending}" in SCREEN
    m = re.search(r"function retryPending[\s\S]*?\n  \}", SCREEN)
    assert m and 'status: "uploading"' in m.group(0)


def test_pending_keeps_file_for_retry():
    # PendingAttachment carries the original File so retry needs no re-pick.
    assert "file?: File;" in API
    m = re.search(r"const pending: PendingAttachment = \{[\s\S]*?\};", SCREEN)
    assert m and re.search(r"\bfile,\n", m.group(0))
