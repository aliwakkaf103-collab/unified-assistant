#!/usr/bin/env python3
"""Apply the the owner-approved Wave 8 Levantine wording from docs/ar-w8-levantine-review.md.

Dry run by default. Only rewrites keys whose current ar value still equals the
"Current" column (so it never overwrites something edited since), keeps {tokens}
identical, and touches only the ar block.

  python3 scripts/apply_ar_w8_review.py                      # dry run, all 49
  python3 scripts/apply_ar_w8_review.py --skip w8Print,w8GoHome --apply
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "ar-w8-levantine-review.md"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"
ROW = re.compile(r"^\| `(w8\w+)` \| (.*?) \| (.*?) \| (.*?) \|$", re.M)
TOKEN = re.compile(r"\{\w+\}")


def parse_rows(doc_text: str) -> list[tuple[str, str, str]]:
    section = doc_text.split("## Already fine")[0]
    return [(k, cur, new) for k, cur, new, _en in ROW.findall(section)]


def apply(doc_text: str, ts_text: str, skip: set[str]) -> tuple[str, list[str], list[str]]:
    """Return (new ts text, applied keys, problems). Only the ar block (before '  en: {') is edited."""
    cut = ts_text.index("\n  en: {")
    ar, rest = ts_text[:cut], ts_text[cut:]
    applied: list[str] = []
    problems: list[str] = []
    for key, cur, new in parse_rows(doc_text):
        if key in skip:
            continue
        if sorted(TOKEN.findall(cur)) != sorted(TOKEN.findall(new)):
            problems.append(f"{key}: token mismatch")
            continue
        pattern = re.compile(r'^(\s*' + re.escape(key) + r': )"' + re.escape(cur) + r'"(,\s*)$', re.M)
        if len(pattern.findall(ar)) != 1:
            problems.append(f"{key}: current value not found exactly once (edited since?)")
            continue
        ar = pattern.sub(lambda m: f'{m.group(1)}"{new}"{m.group(2)}', ar, count=1)
        applied.append(key)
    return ar + rest, applied, problems


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--apply", action="store_true", help="write translations.ts (default: dry run)")
    p.add_argument("--skip", default="", help="comma-separated keys the owner did not approve")
    args = p.parse_args()
    skip = {k.strip() for k in args.skip.split(",") if k.strip()}
    new_text, applied, problems = apply(DOC.read_text(encoding="utf-8"), TRANSLATIONS.read_text(encoding="utf-8"), skip)
    print(f"{'applied' if args.apply else 'would apply'}: {len(applied)} keys, skipped by you: {len(skip)}, problems: {len(problems)}")
    for line in problems:
        print("  PROBLEM", line)
    if problems:
        return 1
    if args.apply:
        TRANSLATIONS.write_text(new_text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
