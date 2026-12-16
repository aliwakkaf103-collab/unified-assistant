"""B130: chat-samples/*.html must not contain real third-party contact details.

Phones and emails in the sample pages are placeholders (+000 000 0000,
contact@example.com). This test fails if a phone-number pattern with real
(non-zero) digits or a non-example email appears in chat-samples.
"""

import re
from pathlib import Path

PHONE_SHAPES = (
    re.compile(r"\+\d[\d ()-]{7,}\d"),   # +000 000 000 0000 / +971-...
    re.compile(r"\(\d{3}\)\s*\d{7,}"),   # (962) 0000000000
    re.compile(r"\b\d{3}[ -]\d{3}[ -]\d{4}\b"),  # 000 000 0000
    re.compile(r"\b\d{9,}\b"),           # licence / long digit runs
)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL_DOMAIN = "example.com"


def _samples_dir() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "chat-samples"
        if candidate.is_dir():
            return candidate
    # The chat-samples pages lived in the legacy parent repository and are not
    # part of the unified tree. Skip (not fail) while the artifact is absent;
    # if the directory is ever added, the PII guard applies in full.
    import pytest

    pytest.skip("chat-samples artifact is not part of the unified repository")


def _pages() -> list[Path]:
    pages = sorted(_samples_dir().glob("*.html"))
    assert pages, "chat-samples holds no .html pages"
    return pages


def test_chat_samples_no_real_phone_digits() -> None:
    for page in _pages():
        text = page.read_text(encoding="utf-8")
        for shape in PHONE_SHAPES:
            for match in shape.finditer(text):
                digits = re.sub(r"\D", "", match.group(0))
                assert not re.search(r"[1-9]", digits), (
                    f"{page.name}: phone-like value with real digits"
                )


def test_chat_samples_only_example_emails() -> None:
    for page in _pages():
        text = page.read_text(encoding="utf-8")
        for match in EMAIL_RE.finditer(text):
            domain = match.group(0).rsplit("@", 1)[1].lower()
            assert domain == ALLOWED_EMAIL_DOMAIN, (
                f"{page.name}: email outside example.com"
            )
