"""Web 502 UX: embedding-quota failures must be friendly and retryable.

Found 2026-12-03: prod knowledge writes (memory create, document upload) 502 with
UPSTREAM_ERROR when the free-tier embedding quota is exhausted. Arabic copy was
already mapped by code, but English users saw the raw provider blob ("Embedding
service error: Gemini ... HTTP 429: Quota exceeded ...") and neither surface
offered a retry - a failed upload had to be re-picked from the file dialog.
"""
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_upstream_error_has_friendly_english_copy() -> None:
    # W14: the code -> copy table lives in api/errorCopy.ts and client.ts consults it.
    table = (SRC / "api/errorCopy.ts").read_text(encoding="utf-8")
    assert "UPSTREAM_ERROR" in table
    assert "An external service is unavailable right now" in table
    client = (SRC / "api/client.ts").read_text(encoding="utf-8")
    assert 'errorCopyFor(code, status, "en")' in client


def test_memory_save_failure_is_retryable() -> None:
    screens = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8") + (SRC / "screens/KnowledgeScreen.tsx").read_text(encoding="utf-8"))
    memory = screens[screens.index("export function MemoryScreen"):screens.index("export function KnowledgeScreen")]
    assert "async function saveMemory()" in memory
    assert 'onRetry={() => void saveMemory()}' in memory
    assert 'retryLabel={t("retry")}' in memory
    # The draft survives a failure so retry resends what the user typed: the
    # fields clear only after a successful save inside saveMemory.
    save = memory[memory.index("async function saveMemory()"):memory.index("async function handleSave")]
    assert save.index('setSubject("")') > save.index("try {")


def test_document_upload_failure_is_retryable_without_repicking() -> None:
    screens = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8") + (SRC / "screens/KnowledgeScreen.tsx").read_text(encoding="utf-8"))
    knowledge = screens[screens.index("export function KnowledgeScreen"):]
    assert "const [failedUpload, setFailedUpload] = useState<File | null>(null);" in knowledge
    assert "async function uploadFile(file: File)" in knowledge
    assert "setFailedUpload(file);" in knowledge
    # The upload branch still owns the banner retry when an upload failed
    # (widened when search failures got their own retry in b3/ux-502-search).
    assert "onRetry={failedUpload ? () => void uploadFile(failedUpload)" in knowledge


def test_knowledge_search_failure_is_retryable() -> None:
    screens = ((SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text(encoding="utf-8") + (SRC / "screens/KnowledgeScreen.tsx").read_text(encoding="utf-8"))
    knowledge = screens[screens.index("export function KnowledgeScreen"):]
    assert "const [searchFailed, setSearchFailed] = useState(false);" in knowledge
    assert "async function runSearch()" in knowledge
    assert "setSearchFailed(true);" in knowledge
    assert "onRetry={failedUpload ? () => void uploadFile(failedUpload) : searchFailed ? () => void runSearch() : undefined}" in knowledge
    # Only the latest failure owns the retry button: each failure clears the other flag.
    assert knowledge.count("setSearchFailed(false);") >= 3  # project switch, upload success/fail, search success


def test_retry_copy_exists_in_both_languages() -> None:
    translations = (SRC / "i18n/translations.ts").read_text(encoding="utf-8")
    assert translations.count("retry:") >= 2


def test_vitest_covers_the_quota_502_shape() -> None:
    vitest = (Path(__file__).resolve().parents[2] / "apps/web/tests/unit/errors.test.ts").read_text(encoding="utf-8")
    assert "embedding-quota 502 (UPSTREAM_ERROR)" in vitest
    assert "embed_requests_per_model_per_day" in vitest
