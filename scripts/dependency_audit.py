#!/usr/bin/env python3
"""H10 Dependency audit report (offline, free).

Reads requirements.txt and apps/web/package.json, reports per dependency: the
declared specifier, whether it is pinned, and (Python) the installed version.
Does not call any vulnerability service; it tells you what to look up.

  python scripts/dependency_audit.py [--json]
"""

from __future__ import annotations

import json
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
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        m = REQ_RE.match(line)
        if m:
            spec = m.group(3) or ""
            out.append({"name": m.group(1), "extras": (m.group(2) or "").strip("[]"), "spec": spec, "pinned": spec.startswith("==")})
    return out


def installed_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def parse_package_json(text: str) -> list[dict]:
    data = json.loads(text)
    out = []
    for section in ("dependencies", "devDependencies"):
        for name, spec in (data.get(section) or {}).items():
            out.append({"name": name, "spec": spec, "section": section, "pinned": bool(re.fullmatch(r"\d+\.\d+\.\d+", spec))})
    return out


def build_report(root: Path = ROOT, version_lookup=installed_version) -> dict:
    py = parse_requirements((root / "requirements.txt").read_text(encoding="utf-8")) if (root / "requirements.txt").exists() else []
    for dep in py:
        dep["installed"] = version_lookup(dep["name"])
    pkg = root / "apps" / "web" / "package.json"
    js = parse_package_json(pkg.read_text(encoding="utf-8")) if pkg.exists() else []
    return {
        "python": py,
        "javascript": js,
        "summary": {
            "python_total": len(py), "python_unpinned": sum(1 for d in py if not d["pinned"]),
            "python_not_installed": sum(1 for d in py if d["installed"] is None),
            "js_total": len(js), "js_unpinned": sum(1 for d in js if not d["pinned"]),
        },
    }


if __name__ == "__main__":
    report = build_report()
    if "--json" in sys.argv:
        print(json.dumps(report, indent=2))
    else:
        for k, v in report["summary"].items():
            print(f"{k}: {v}")
    sys.exit(0)
