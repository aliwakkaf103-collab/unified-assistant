#!/usr/bin/env python3
"""Convert a ChatGPT data export into clean markdown files for A30's knowledge base.

Usage:
    python scripts/convert_chatgpt_export.py --input conversations.json --out-dir out/
    python scripts/convert_chatgpt_export.py --input chatgpt-export.zip --out-dir out/

The ChatGPT export zip holds conversations.json: a list of conversations, each
with a mapping of message nodes. This walks each conversation's branch in order
and writes one UTF-8 markdown file per conversation (the owner's turns and the
assistant's turns, dated), which upload cleanly through POST /api/v1/documents/upload
as text/markdown.

Care notes:
- The export is untrusted personal data: it is converted verbatim, never sent
  anywhere by this script.
- Empty / system-only conversations are skipped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path


def load_conversations(path: Path) -> list[dict]:
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as zf:
            names = [n for n in zf.namelist() if n.endswith("conversations.json")]
            if not names:
                raise SystemExit("no conversations.json found inside the zip")
            with zf.open(names[0]) as fh:
                return json.load(fh)
    return json.loads(path.read_text(encoding="utf-8"))


def iter_messages(conv: dict) -> list[dict]:
    """Return the conversation's messages in order along the main branch.

    Some exports ship nodes whose `children` arrays are empty; then the tree is
    rebuilt from `parent` pointers and siblings ordered by create_time, following
    the latest branch (ChatGPT's current branch).
    """
    mapping = conv.get("mapping") or {}
    if not mapping:
        return []
    children: dict[str, list[str]] = {}
    if any(n.get("children") for n in mapping.values()):
        children = {nid: list(n.get("children") or []) for nid, n in mapping.items()}
    else:
        for nid, n in mapping.items():
            parent = n.get("parent")
            if parent:
                children.setdefault(parent, []).append(nid)
        for lst in children.values():
            lst.sort(key=lambda nid: ((mapping.get(nid) or {}).get("message") or {}).get("create_time") or 0)
    roots = [n for n in mapping.values() if not n.get("parent")]
    if not roots:
        return []
    node = roots[0]
    out: list[dict] = []
    seen: set[str] = set()
    while node and node.get("id") not in seen:
        seen.add(node.get("id"))
        msg = node.get("message")
        if msg:
            out.append(msg)
        branch = children.get(node.get("id")) or []
        node = mapping.get(branch[-1]) if branch else None
    return out


def message_text(msg: dict) -> tuple[str, str] | None:
    author = (msg.get("author") or {}).get("role") or ""
    if author not in {"user", "assistant"}:
        return None
    content = msg.get("content") or {}
    if content.get("content_type") not in {"text", "multimodal_text"}:
        return None
    parts = [p for p in (content.get("parts") or []) if isinstance(p, str)]
    text = "\n".join(parts).strip()
    if not text:
        return None
    return author, text


def slugify(title: str, fallback: str) -> str:
    slug = re.sub(r"[^\w\-]+", "-", title.strip(), flags=re.UNICODE).strip("-")
    return (slug[:60] or fallback)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="conversations.json or the export zip")
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    convs = load_conversations(Path(args.input))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for i, conv in enumerate(convs):
        title = (conv.get("title") or "").strip() or f"conversation-{i}"
        rows: list[str] = [f"# {title}\n"]
        created = conv.get("create_time")
        if created:
            rows.append(f"تاريخ المحادثة: {int(created)}\n")
        count = 0
        for msg in iter_messages(conv):
            parsed = message_text(msg)
            if not parsed:
                continue
            author, text = parsed
            rows.append(f"\n## {'علي' if author == 'user' else 'المساعد'}\n\n{text}\n")
            count += 1
        if count == 0:
            continue
        path = out_dir / f"{i:04d}-{slugify(title, f'conv-{i}')}.md"
        path.write_text("\n".join(rows), encoding="utf-8")
        written += 1

    print(f"conversations read: {len(convs)}; markdown files written: {written}; out: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
