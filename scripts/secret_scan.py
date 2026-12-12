#!/usr/bin/env python3
"""I03 Secret scan for pushes.

Scans added lines of a git diff (default: everything not yet on origin) for
credential-shaped strings. Used by scripts/githooks/pre-push. Matches are reported
as file:line plus the rule name, NEVER the matched text.

  python scripts/secret_scan.py [--range origin/main..HEAD]
  git diff ... | python scripts/secret_scan.py --stdin
Exit 1 when something is found. To allow a false positive add "secret-scan:allow" to that line.
"""

from __future__ import annotations

import re
import subprocess
import sys
from typing import Iterable

RULES = {
    "github-token": re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    "openai-style-key": re.compile(r"\bsk-[A-Za-z0-9_\-]{24,}\b"),
    "google-api-key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    "google-oauth-secret": re.compile(r"\bGOCSPX-[0-9A-Za-z_\-]{20,}\b"),
    "aws-access-key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "slack-token": re.compile(r"\bxox[abprs]-[0-9A-Za-z\-]{20,}\b"),
    "private-key-block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |)PRIVATE KEY-----"),
    "render-api-key": re.compile(r"\brnd_[A-Za-z0-9]{24,}\b"),
    "assigned-secret": re.compile(r"""(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b["']?\s*[:=]\s*["'][^"'\s$<{][^"'\s]{11,}["']"""),
}
ALLOW_MARK = "secret-scan:allow"
PLACEHOLDER_HINTS = ("example", "changeme", "replace-with", "your-", "placeholder", "dummy", "xxxx", "<", "test")


def scan_lines(lines: Iterable[str], filename: str = "?") -> list[tuple[str, int, str]]:
    hits = []
    for no, line in enumerate(lines, 1):
        if ALLOW_MARK in line:
            continue
        for name, rx in RULES.items():
            m = rx.search(line)
            if not m:
                continue
            if name == "assigned-secret" and any(h in m.group(0).lower() for h in PLACEHOLDER_HINTS):
                continue
            hits.append((filename, no, name))
    return hits


def scan_diff(diff_text: str) -> list[tuple[str, int, str]]:
    """Scan only added lines of a unified diff; line numbers are the new-file lines."""
    hits: list[tuple[str, int, str]] = []
    current, new_no = "?", 0
    for raw in diff_text.splitlines():
        if raw.startswith("+++ "):
            current = raw[4:].removeprefix("b/")
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            new_no = int(m.group(1)) - 1 if m else 0
        elif raw.startswith("+") and not raw.startswith("+++"):
            new_no += 1
            for h in scan_lines([raw[1:]], current):
                hits.append((current, new_no, h[2]))
        elif not raw.startswith("-"):
            new_no += 1
    return hits


def main(argv: list[str]) -> int:
    if "--stdin" in argv:
        diff = sys.stdin.read()
    else:
        rng = argv[argv.index("--range") + 1] if "--range" in argv else "origin/main..HEAD"
        diff = subprocess.run(["git", "diff", "--unified=0", rng], capture_output=True, text=True, check=False).stdout
    hits = scan_diff(diff)
    for f, n, rule in hits:
        print(f"SECRET? {f}:{n} rule={rule}")
    if hits:
        print(f"{len(hits)} possible secret(s) in added lines; push blocked. Rotate anything real; mark false positives with '{ALLOW_MARK}'.", file=sys.stderr)
        return 1
    print("secret scan clean")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
