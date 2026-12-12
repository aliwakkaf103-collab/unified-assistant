#!/usr/bin/env python3
"""I10 Dependency pinning review.

Classifies every Python requirement (open lower bound / compatible release / exact pin / unconstrained)
and, using the versions installed right now, prints a suggested constraints file
(``name==installed``) you can review and commit as ``constraints.txt``.  It never edits requirements.txt.

  python scripts/pinning_review.py [--constraints]
"""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQ_RE = re.compile(r"^\s*([A-Za-z0-9_.\-]+)(\[[^\]]+\])?\s*((?:==|>=|<=|~=|!=|<|>)[^#;\s]*)?")


def parse_requirements(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        m = REQ_RE.match(line)
        if m:
            out.append({"name": m.group(1), "spec": m.group(3) or ""})
    return out


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def classify(spec: str) -> str:
    if not spec:
        return "unconstrained"
    if spec.startswith("=="):
        return "exact"
    if spec.startswith("~="):
        return "compatible"
    if spec.startswith(">=") and "," not in spec:
        return "open-lower-bound"
    return "bounded"


def review(requirements_text: str, version_lookup=installed_version) -> dict:
    items = []
    for dep in parse_requirements(requirements_text):
        kind = classify(dep["spec"])
        installed = version_lookup(dep["name"])
        items.append({"name": dep["name"], "spec": dep["spec"], "kind": kind, "installed": installed,
                      "suggest": f"{dep['name']}=={installed}" if installed else None,
                      "risk": "review" if kind in ("open-lower-bound", "unconstrained") else "ok"})
    return {"items": items, "needs_review": sum(1 for i in items if i["risk"] == "review")}


def constraints_text(result: dict) -> str:
    return "\n".join(i["suggest"] for i in result["items"] if i["suggest"]) + "\n"


if __name__ == "__main__":
    res = review((ROOT / "requirements.txt").read_text(encoding="utf-8"))
    if "--constraints" in sys.argv:
        print(constraints_text(res), end="")
    else:
        for i in res["items"]:
            print(f"{i['risk']:6} {i['kind']:17} {i['name']} {i['spec']} (installed {i['installed']})")
        print(f"{res['needs_review']} of {len(res['items'])} need review")
