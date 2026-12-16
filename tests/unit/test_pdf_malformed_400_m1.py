"""Lead fix (prober finding): a malformed PDF must be a 400, not a 500."""
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    if str(ROOT_DIR / pkg) not in sys.path:
        sys.path.insert(0, str(ROOT_DIR / pkg))

from worker.documents import DocumentSecurityError, extract_segments


@pytest.mark.parametrize("raw", [b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n", b"%PDF-1.7 garbage", b"%PDF-"])
def test_malformed_pdf_is_document_error(raw):
    with pytest.raises(DocumentSecurityError):
        extract_segments(raw, mime_type="application/pdf")
