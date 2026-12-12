"""B7 docs lane: guard checks for the docs this lane owns (B091-B110)."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

AI_PLATFORM = Path(__file__).resolve().parents[2]
# In the unified repository the AI-Platform tree IS the repository root (the
# old My-workspace parent layout no longer exists). Fall back to the legacy
# parent only when this tree is still nested inside it.
REPO_ROOT = AI_PLATFORM if (AI_PLATFORM / ".github").exists() or not (AI_PLATFORM.parents[3] / ".github").exists() else AI_PLATFORM.parents[3]
DOCS = AI_PLATFORM / "docs"

# Docs written or refreshed by the b7 docs lane in this batch.
B7_DOCS = [
    DOCS / "FAQ_AR.md",
    DOCS / "API_REFERENCE.md",
    DOCS / "ARCHITECTURE_ONE_PAGER.md",
    DOCS / "BACKLOG_PROCESS.md",
    DOCS / "GLOSSARY_AR_EN.md",
    DOCS / "GLOSSARY_REVIEW.md",
    DOCS / "PRIVACY_NOTE_AR.md",
    DOCS / "ROLLBACK_REHEARSAL.md",
    DOCS / "SUPPORT_CONTACT_SETUP.md",
    DOCS / "release" / "CHANGELOG_since_53d68ff8.md",
    DOCS / "release" / "V0_1_RC1_RELEASE_NOTES_DRAFT.md",
    DOCS / "release" / "V0_1_KNOWN_LIMITS.md",
    DOCS / "release" / "V0_1_HANDOVER_PACK_AR.md",
    REPO_ROOT / "CONTRIBUTING.md",
    REPO_ROOT / "SECURITY.md",
]

MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
SECRET = re.compile(
    r"((?<![A-Za-z0-9])sk-[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_-]{10,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?<![A-Za-z0-9])rnd_[A-Za-z0-9]{8,})"
)


@pytest.mark.parametrize("doc", B7_DOCS, ids=lambda p: p.name)
def test_doc_exists(doc: Path) -> None:
    assert doc.is_file(), f"missing {doc}"


@pytest.mark.parametrize("doc", B7_DOCS, ids=lambda p: p.name)
def test_relative_markdown_links_resolve(doc: Path) -> None:
    if not doc.is_file():
        pytest.skip("doc not present")
    for link in MD_LINK.findall(doc.read_text(encoding="utf-8")):
        if link.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = (doc.parent / link.split("#")[0]).resolve()
        assert target.exists(), f"{doc.name}: broken relative link {link}"


@pytest.mark.parametrize("doc", B7_DOCS, ids=lambda p: p.name)
def test_no_emails_or_secret_patterns(doc: Path) -> None:
    if not doc.is_file():
        pytest.skip("doc not present")
    text = doc.read_text(encoding="utf-8")
    assert not EMAIL.search(text), f"{doc.name}: contains an email address"
    assert not SECRET.search(text), f"{doc.name}: contains a secret-looking token"


def test_secret_pattern_requires_token_boundary() -> None:
    """Endpoint paths like /task-templates contain sk-templates, which is not a key."""
    assert not SECRET.search("`GET/POST /task-templates`")
    assert not SECRET.search("a random_grnd_abcdefgh mention")
    assert SECRET.search("key sk-AbCdEfGhIjKl leaked"), "standalone keys still flagged"
    assert SECRET.search("token rnd_AbCdEfGh leaked"), "standalone rnd_ tokens still flagged"


def test_app_guide_json_valid() -> None:
    guide = DOCS / "app-guide" / "APP_GUIDE_AR.json"
    if not guide.is_file():
        pytest.skip("app-guide lands with the b7/app-guide patch")
    data = json.loads(guide.read_text(encoding="utf-8"))
    assert data["schema_version"] and data["language"] == "ar"
    sections = data["sections"]
    ids = [s["id"] for s in sections]
    assert len(ids) == len(set(ids)), "duplicate section ids"
    allowed = {"available", "soon"}
    for section in sections:
        assert section.get("title"), f"section {section.get('id')} has no title"
        for item in section.get("items", []):
            assert item.get("label"), f"section {section['id']}: item without label"
            assert item.get("status") in allowed, f"{section['id']}/{item.get('label')}: bad status {item.get('status')!r}"


def _bold_arabic_labels(doc: Path) -> set[str]:
    spans = re.findall(r"\*\*([^*]+)\*\*", doc.read_text(encoding="utf-8"))
    labels = set()
    for span in spans:
        core = span.strip().strip(":").removeprefix("+").strip()
        if re.search(r"[؀-ۿ]", core):
            labels.add(core)
    return labels





def test_issue_templates_have_frontmatter() -> None:
    folder = REPO_ROOT / ".github" / "ISSUE_TEMPLATE"
    templates = sorted(folder.glob("*.md"))
    assert templates, "no issue templates"
    for tpl in templates:
        text = tpl.read_text(encoding="utf-8")
        assert text.startswith("---"), f"{tpl.name}: no frontmatter"
        head = text.split("---", 2)[1]
        assert "name:" in head and "about:" in head, f"{tpl.name}: frontmatter needs name: and about:"
