"""Static supply-chain checks: workflow permissions, action pinning, container users."""
import re
from pathlib import Path

import pytest

AI = Path(__file__).resolve().parents[2]
# The unified source tree is the checkout root. In the old nested layout the
# parent owns the live workflows; never search outside the checkout.
REPO = AI.parent if AI.name == "AI-Platform" and not (AI / ".git").exists() and (AI.parent / ".git").exists() else AI


@pytest.fixture(scope="module")
def workflows():
    path = REPO / ".github" / "workflows"
    files = sorted((*path.glob("*.yml"), *path.glob("*.yaml")))
    assert files, f"Cannot verify live workflow controls: no workflow YAML at {path}"
    return files


SHA = re.compile(r"^[0-9a-f]{40}$")


def test_every_workflow_declares_top_level_permissions(workflows):
    for wf in workflows:
        assert re.search(r"(?m)^permissions:", wf.read_text()), wf.name


def test_no_pull_request_target_or_workflow_run(workflows):
    for wf in workflows:
        text = wf.read_text()
        assert "pull_request_target" not in text, wf.name
        assert not re.search(r"(?m)^\s*workflow_run:", text), wf.name


def test_third_party_actions_pinned_to_commit_sha(workflows):
    for wf in workflows:
        for m in re.finditer(r"(?m)^\s*(?:- )?uses:\s*(\S+)", wf.read_text()):
            ref = m.group(1)
            if ref.startswith("./"):
                continue
            assert "@" in ref and SHA.match(ref.split("@", 1)[1]), f"{wf.name}: {ref}"


def test_no_untrusted_event_fields_in_run_scripts(workflows):
    bad = re.compile(r"github\.(head_ref|event\.(pull_request\.(title|body|head\.ref)|issue\.(title|body)|comment\.body))")
    for wf in workflows:
        assert not bad.search(wf.read_text()), wf.name


def test_dockerfiles_run_as_non_root():
    for df in (AI / "infra" / "containers").glob("Dockerfile.*"):
        users = re.findall(r"(?m)^USER\s+(\S+)", df.read_text())
        assert users and users[-1] not in ("root", "0", "0:0"), df.name


def test_dockerignore_excludes_secrets_and_db():
    text = (AI / ".dockerignore").read_text()
    for entry in (".env", "*.db", "**/node_modules"):
        assert entry in text


def test_ci_pip_audit_covers_the_pinned_tree(workflows):
    """Every live CI dependency audit must run against requirements-constraints.txt (the
    exact versions the images install), not the floating ranges in requirements.txt."""
    audited = 0
    for wf in workflows:
        text = wf.read_text(encoding="utf-8")
        if "pip-audit" not in text:
            continue
        audited += 1
        assert "pip-audit -r requirements-constraints.txt" in text, f"{wf.name} audits unpinned requirements"
        floating = text.replace("requirements-constraints.txt", "")
        assert "pip-audit -r requirements.txt" not in floating, f"{wf.name} audits floating requirements"
    assert audited, "no live workflow runs pip-audit; the dependency audit is gone"


def test_no_shadow_workflow_directory_inside_the_project():
    """GitHub only runs <repo-root>/.github/workflows. A .github/workflows directory inside
    AI-Platform never executes but looks authoritative, so it must not exist."""
    if AI != REPO:
        assert not (AI / ".github" / "workflows").exists(), "dead shadow workflows reappeared under AI-Platform/.github"
