#!/usr/bin/env python3
"""B102: spot-check docs/API_REFERENCE.md against openapi.yaml.

API_REFERENCE.md is the curated human reference; openapi.yaml (and
docs/API_ENDPOINTS.generated.md) is the full generated surface. This check therefore
verifies one direction strictly: every endpoint path the doc mentions must exist in the
spec (placeholder names are normalised, since the doc writes generic `{id}`). It also
reports how many spec paths the curated doc does not cover, as information only.

Usage: python scripts/check_api_reference.py
Exit 1 when a documented path is not in the spec.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OPENAPI = ROOT / "openapi.yaml"
API_REF = ROOT / "docs" / "API_REFERENCE.md"

PLACEHOLDER = re.compile(r"\{[^}]+\}")


def norm(path: str) -> str:
    """Normalise placeholders and strip a trailing slash."""
    return PLACEHOLDER.sub("{}", path.rstrip("/"))


def openapi_paths(text: str) -> set[str]:
    paths: set[str] = set()
    in_paths = False
    for line in text.splitlines():
        if re.match(r"^paths:\s*$", line):
            in_paths = True
            continue
        if in_paths:
            if line and not line.startswith(" "):
                break  # left the paths block
            m = re.match(r"^  (/\S*):\s*$", line)
            if m:
                paths.add(m.group(1))
    return paths


def doc_paths(text: str) -> set[str]:
    """Endpoint paths mentioned in the doc, with or without the /api/v1 prefix.

    The doc lists endpoints like `GET/POST /conversations` (the base path is declared
    once), so both shapes are collected. Only tokens inside backticks count.
    """
    out: set[str] = set()
    for tick in re.findall(r"`([^`]+)`", text):
        for m in re.finditer(r"(?<![\w/])/(api/v1/)?[a-z][a-z0-9_/{}/\-]*", tick):
            p = m.group(0).rstrip("/")
            if p == "/api/v1" or p.count("/") < (3 if m.group(1) else 2):
                continue  # base path alone, or one segment: not an endpoint
            full = p if p.startswith("/api/v1/") else "/api/v1" + p
            out.add(PLACEHOLDER.sub("{}", full))
    return out


def main() -> int:
    spec = {norm(p) for p in openapi_paths(OPENAPI.read_text(encoding="utf-8"))}
    spec = {p if p.startswith("/api/v1/") else "/api/v1" + p for p in spec}
    doc = doc_paths(API_REF.read_text(encoding="utf-8"))
    bogus = sorted(p for p in doc if p not in spec)
    uncovered = len(spec - doc)
    print(f"openapi.yaml paths: {len(spec)}; covered by API_REFERENCE.md: {len(doc & spec)}; not covered (curated subset): {uncovered}")
    if bogus:
        print(f"documented but NOT in the spec ({len(bogus)}):")
        for p in bogus:
            print(f"  {p}")
        print("DRIFT: fix or drop these in docs/API_REFERENCE.md.")
        return 1
    print("OK: every path the doc mentions exists in openapi.yaml.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
