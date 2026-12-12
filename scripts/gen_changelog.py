#!/usr/bin/env python3
"""J09 Changelog automation: build a CHANGELOG section from git commit subjects.

Commits whose subject starts with a track id ("E02: ...", "H05 - ...") are grouped under
that track's lane letter; everything else goes under "Other".  No network, no tokens.

  python scripts/gen_changelog.py [--since REF] [--until REF] [--title "Release X"]
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import defaultdict

TRACK_RE = re.compile(r"^\s*(?:B\d\s+)?([A-Z])(\d{2})\s*[:\-]\s*(.+)$")
LANES = {
    "A": "Auth & access", "B": "Security dashboards", "C": "Subscriber dashboards", "D": "Chat",
    "E": "Memory & knowledge", "F": "Agents & skills", "G": "Email & integrations",
    "H": "Platform & reliability", "I": "Security hardening", "J": "Android, docs & delivery",
}


def parse_subject(subject: str) -> tuple[str, str]:
    m = TRACK_RE.match(subject)
    if not m:
        return "Other", subject.strip()
    lane = LANES.get(m.group(1), "Other")
    return lane, f"{m.group(1)}{m.group(2)}: {m.group(3).strip()}"


def render(subjects: list[str], title: str = "Unreleased") -> str:
    groups: dict[str, list[str]] = defaultdict(list)
    for s in subjects:
        if not s.strip() or s.startswith("Merge "):
            continue
        lane, text = parse_subject(s)
        groups[lane].append(text)
    lines = [f"## {title}", ""]
    for lane in [*LANES.values(), "Other"]:
        if groups.get(lane):
            lines.append(f"### {lane}")
            lines += [f"- {t}" for t in sorted(groups[lane])]
            lines.append("")
    if len(lines) == 2:
        lines.append("_No changes._")
    return "\n".join(lines).rstrip() + "\n"


def git_subjects(since: str | None, until: str = "HEAD") -> list[str]:
    rng = f"{since}..{until}" if since else until
    out = subprocess.run(["git", "log", "--no-merges", "--pretty=%s", rng], capture_output=True, text=True, check=True)
    return out.stdout.splitlines()


def main(argv: list[str]) -> int:
    def opt(name: str, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    print(render(git_subjects(opt("--since"), opt("--until", "HEAD")), opt("--title", "Unreleased")), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
