"""B134: no PostHog key material in tracked repo content.

The web bundle's project key (phc_...) is public by design and is injected at
build time from the Render dashboard (VITE_POSTHOG_PROJECT_TOKEN); it must not
be committed. A personal API key (phx_...) is a secret and must never appear.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

PHC = re.compile(r"phc_[A-Za-z0-9]+")
PHX = re.compile(r"phx_[A-Za-z0-9]+")
ALLOWED_PHC = {"phc_test"}  # placeholder used by web analytics unit tests
SKIP_DIRS = {".git", "node_modules", "dist", "__pycache__", ".venv", "build"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".ico", ".woff", ".woff2", ".mp4", ".zip", ".apk", ".mapping"}
MAX_BYTES = 2_000_000


def _repo_root() -> Path:
    parents = list(Path(__file__).resolve().parents)
    for parent in parents:
        if (parent / ".git").exists() and (parent / "01_Projects").is_dir():
            return parent
    # Unified repository: the AI-Platform tree itself is the git root.
    for parent in parents:
        if (parent / ".git").exists():
            return parent
    raise AssertionError("repo root not found above tests/unit")


def _tracked_text_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            p = Path(dirpath) / name
            if p.suffix.lower() in SKIP_SUFFIXES:
                continue
            try:
                if p.stat().st_size > MAX_BYTES:
                    continue
                yield p, p.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue


def test_no_posthog_personal_api_key_anywhere() -> None:
    for p, text in _tracked_text_files(_repo_root()):
        assert not PHX.search(text), f"phx_ personal API key pattern in {p}"


def test_no_committed_posthog_project_key() -> None:
    for p, text in _tracked_text_files(_repo_root()):
        for match in PHC.finditer(text):
            assert match.group(0) in ALLOWED_PHC, f"committed phc_ project key in {p}"
