"""Inventory one reviewed SKILL.md archive as inert skill-foundry drafts.

An archive digest identifies the exact source accepted by a separate review.
It does not grant tools, permission to distribute, or authority to execute.
This tool never expands an archive on disk or copies source prose into a draft.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import stat
from pathlib import Path
from zipfile import ZipFile

from worker.skill_sandbox import validate_skill_manifest

if __package__:
    from .skill_reference_metadata import SHA256, SLUG, reference_draft
else:
    from skill_reference_metadata import SHA256, SLUG, reference_draft
_MAX_ARCHIVE = 24 * 1024 * 1024
_MAX_MEMBER = 192 * 1024
_MAX_TOTAL = 12 * 1024 * 1024
_MAX_ENTRIES = 5000


def stage(path: Path, namespace: str, expected_sha256: str) -> list[dict]:
    if not SLUG.fullmatch(namespace) or len(namespace) > 24 or not SHA256.fullmatch(expected_sha256):
        raise ValueError('Expected a fixed namespace and reviewed archive digest')
    with path.open('rb') as fd:
        archive = fd.read(_MAX_ARCHIVE + 1)
    if len(archive) > _MAX_ARCHIVE or hashlib.sha256(archive).hexdigest() != expected_sha256:
        raise ValueError('Archive size or digest mismatch')
    import io

    drafts, seen, total = [], set(), 0
    with ZipFile(io.BytesIO(archive)) as z:
        if len(z.infolist()) > _MAX_ENTRIES:
            raise ValueError('Archive entry limit exceeded')
        for info in sorted(z.infolist(), key=lambda i: i.filename):
            member = info.filename
            if not member.endswith('/SKILL.md'):
                continue
            parts = member.split('/')
            if not all(SLUG.fullmatch(part) for part in parts[:-1]) or not 3 <= len(parts) <= 6:
                raise ValueError('Invalid SKILL.md member path')
            slug = parts[-2]
            if slug in seen or info.flag_bits & 1 or stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError('Duplicate, encrypted or linked SKILL.md member')
            seen.add(slug)
            total += info.file_size
            if not 0 < info.file_size <= _MAX_MEMBER or total > _MAX_TOTAL:
                raise ValueError('SKILL.md size limit exceeded')
            with z.open(info) as src:
                data = src.read(_MAX_MEMBER + 1)
            if len(data) != info.file_size:
                raise ValueError('SKILL.md length mismatch')
            data.decode('utf-8')  # Validate format without running or importing Markdown.
            draft=reference_draft(namespace, slug, expected_sha256, member, hashlib.sha256(data).hexdigest())
            if validate_skill_manifest(draft['manifest']):
                raise ValueError('Draft does not match the expected manifest schema')
            drafts.append(draft)
    if not drafts:
        raise ValueError('Archive contains no SKILL.md entries')
    return drafts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--namespace', required=True)
    parser.add_argument('--sha256', required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.archive, args.namespace, args.sha256), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
