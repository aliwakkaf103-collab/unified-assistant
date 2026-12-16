#!/usr/bin/env python3
"""Import the owner's ChatGPT export into A30: raw archive as documents, distilled facts as candidate memories.

Two modes (default: both):
  documents - every conversation becomes a markdown document in his knowledge base
              (full fidelity, immediately searchable via knowledge/search).
  memories  - each substantive conversation is distilled by the chat model into a few
              durable facts about the owner, filed as CANDIDATE memory items
              (source "chatgpt-import"); nothing becomes active without his approval.

Usage:
    A30_IMPORT_PASSWORD='...' GEMINI_API_KEY='...' \
    python scripts/import_chatgpt_export.py \
        --api-url http://localhost:8000 \
        --email ali@example.com --input chatgpt-export.zip [--mode both] [--dry-run]

Pacing: ~1 API request/second (API limit is 120/min/IP) and a few seconds between
model calls for the free Gemini tier. Resumable: documents already uploaded (same
filename) are skipped, and memory facts whose subject already exists are skipped.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from convert_chatgpt_export import iter_messages, load_conversations, message_text, slugify  # noqa: E402

IMPORT_SOURCE = "chatgpt-import"
STATE_FILE = Path(os.getenv("A30_IMPORT_STATE", "/tmp/w/chatgpt_import_state.json"))
DISTILL_MODEL = os.getenv("A30_IMPORT_MODEL", "gemini-3.5-flash-lite")

DISTILL_PROMPT = """من هالمحادثة الكاملة بين علي ومساعد ذكاء اصطناعي سابق، استخرج فقط الحقائق الدائمة عن علي نفسه يلي بيفيد يعرفها مساعده الجديد: تفضيلاته، عاداته، مشاريعه، أهدافه، قواعده، معلومات شخصية مهمة، شو بيحب وشو بيكره.
تجاهل: التحيات، الأسئلة العابرة، المعلومات العامة يلي ما تخص علي، وأي شي قاله المساعد (حتى لو صحيح) إلا إذا أكّدو علي بكلامه.
رد فقط بمصفوفة JSON بدون أي نص زيادة، بالشكل:
[{"subject": "عنوان قصير", "memory_type": "semantic", "category": "preference", "content": "الحقيقة بجملة وحدة"}]
القيم المسموحة لـ memory_type: working, episodic, semantic, procedural, profile.
القيم المسموحة لـ category: preference, fact, project_context, instruction, reference.
حد أقصى 3 حقائق من المحادثة الوحدة، وإذا ما في شي يستاهل رد بـ [] فقط."""


def build_transcript(conv: dict, max_chars: int = 6000) -> str:
    lines: list[str] = []
    for msg in iter_messages(conv):
        parsed = message_text(msg)
        if not parsed:
            continue
        author, text = parsed
        lines.append(f"{'علي' if author == 'user' else 'المساعد'}: {text}")
    out = "\n".join(lines)
    return out[:max_chars]


MAX_DOC_CHARS = 60_000  # larger docs exceed the embedding tokens-per-minute budget in one request


def split_markdown(filename: str, body: str) -> list[tuple[str, str]]:
    """Split an oversized transcript at message boundaries into <= MAX_DOC_CHARS parts."""
    if len(body) <= MAX_DOC_CHARS:
        return [(filename, body)]
    sections = body.split("\n## ")
    header, blocks = sections[0], ["## " + s for s in sections[1:]]
    parts: list[str] = []
    current = header
    for block in blocks:
        if len(current) + len(block) + 1 > MAX_DOC_CHARS and current != header:
            parts.append(current)
            current = header + "\n"
        current += "\n" + block
    parts.append(current)
    stem = filename[:-3] if filename.endswith(".md") else filename
    if len(parts) == 1:
        return [(filename, parts[0])]
    return [(f"{stem}-part{i + 1}.md", p) for i, p in enumerate(parts)]


def conversation_markdown(conv: dict, index: int) -> tuple[str, str] | None:
    title = (conv.get("title") or "").strip() or f"conversation-{index}"
    rows: list[str] = [f"# {title}\n"]
    count = 0
    for msg in iter_messages(conv):
        parsed = message_text(msg)
        if not parsed:
            continue
        author, text = parsed
        rows.append(f"\n## {'علي' if author == 'user' else 'المساعد'}\n\n{text}\n")
        count += 1
    if count == 0:
        return None
    return f"chatgpt-export/{index:04d}-{slugify(title, f'conv-{index}')}.md", "\n".join(rows)


def distill(client: httpx.Client, api_key: str, transcript: str, known_subjects: list[str]) -> list[dict]:
    prompt = DISTILL_PROMPT
    if known_subjects:
        prompt += "\n\nهاد المواضيع محفوظة عنده من قبل، لا تستخرج شي بيغطيها أو بيشبهها:\n- " + "\n- ".join(known_subjects[:50])
    body = {"contents": [{"role": "user", "parts": [{"text": prompt + "\n\nالمحادثة:\n" + transcript}]}]}
    text = ""
    for attempt in range(3):
        resp = client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{DISTILL_MODEL}:generateContent",
            params={"key": api_key},
            json=body,
            timeout=60,
        )
        if resp.status_code == 429 and attempt < 2:
            time.sleep(20 * (attempt + 1))
            continue
        resp.raise_for_status()
        payload = resp.json()
        candidates = payload.get("candidates") or []
        parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        text = "\n".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        start, end = text.find("["), text.rfind("]")
        if start != -1 and end > start:
            text = text[start : end + 1]
            break
        if attempt < 2:
            time.sleep(5)
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return []
    data = json.loads(text[start : end + 1])
    out = []
    valid_mt = {"working", "episodic", "semantic", "procedural", "profile"}
    valid_cat = {"preference", "fact", "project_context", "instruction", "reference"}
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        subject = str(item.get("subject", "")).strip()[:120]
        content = str(item.get("content", "")).strip()[:600]
        if not subject or not content:
            continue
        mt = str(item.get("memory_type", "semantic")).strip()
        cat = str(item.get("category", "fact")).strip()
        out.append({"subject": subject, "memory_type": mt if mt in valid_mt else "semantic",
                    "category": cat if cat in valid_cat else "fact", "content": content})
    return out[:3]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", default=os.getenv("A30_IMPORT_PASSWORD"))
    ap.add_argument("--input", required=True, help="conversations.json or the export zip")
    ap.add_argument("--mode", choices=["documents", "memories", "both"], default="both")
    ap.add_argument("--max-conversations", type=int, default=0)
    ap.add_argument("--min-messages", type=int, default=4, help="min user+assistant turns for distillation")
    ap.add_argument("--delay", type=float, default=1.0)
    ap.add_argument("--distill-delay", type=float, default=4.0)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if not args.password:
        print("password required (--password or A30_IMPORT_PASSWORD)", file=sys.stderr)
        return 2
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if args.mode in ("memories", "both") and not api_key and not args.dry_run:
        print("GEMINI_API_KEY required for memories mode", file=sys.stderr)
        return 2

    convs = load_conversations(Path(args.input))
    if args.max_conversations:
        convs = convs[: args.max_conversations]
    print(f"conversations to process: {len(convs)}")

    base = args.api_url.rstrip("/")
    stats = {"docs_uploaded": 0, "docs_skipped": 0, "convs_distilled": 0, "candidates": 0, "skipped_thin": 0}
    with httpx.Client(base_url=base, timeout=90) as client:
        if not args.dry_run:
            login = client.post("/api/v1/auth/session", json={"email": args.email, "password": args.password})
            if login.status_code != 200:
                print(f"login failed: {login.status_code} {login.text[:200]}", file=sys.stderr)
                return 1
            data = login.json()["data"]
            headers = {"X-CSRF-Token": data["csrf_token"], "Authorization": f"Bearer {data['access_token']}"}
        else:
            headers = {}

        existing_docs: set[str] = set()
        existing_subjects: set[str] = set()
        if not args.dry_run:
            docs = client.get("/api/v1/documents", headers=headers, params={"limit": 100})
            if docs.status_code == 200:
                payload = docs.json().get("data", {})
                for d in payload.get("items", []):
                    name = str(d.get("filename"))
                    if not name.startswith("chatgpt-export/"):
                        existing_docs.add(name)
                        continue
                    status = str(d.get("status"))
                    if status == "indexed":
                        existing_docs.add(name)
                    elif status in ("failed", "processing", "pending"):
                        # incomplete upload from an earlier run: remove and re-upload
                        client.delete(f"/api/v1/documents/{d.get('id')}", headers=headers)
                        print(f"  removed incomplete doc: {name} ({status})", file=sys.stderr)
                        time.sleep(args.delay)
            mems = client.get("/api/v1/memory/search", headers=headers, params={"limit": 100})
            if mems.status_code == 200:
                existing_subjects = {str(m.get("subject")) for m in mems.json().get("data", {}).get("items", [])}
        print(f"existing documents: {len(existing_docs)}; existing memory subjects: {len(existing_subjects)}")

        for i, conv in enumerate(convs):
            md = conversation_markdown(conv, i)
            title = (conv.get("title") or "").strip() or f"conversation-{i}"

            if args.mode in ("documents", "both"):
                if not md:
                    stats["docs_skipped"] += 1
                else:
                    filename, body = md
                    for part_name, part_body in split_markdown(filename, body):
                        if part_name in existing_docs:
                            stats["docs_skipped"] += 1
                            continue
                        if not args.dry_run:
                            payload = {
                                "filename": part_name, "mime_type": "text/markdown",
                                # big chunks: the API embeds each chunk sequentially in-request,
                                # so small chunks blow the embedding RPM limit and the proxy timeout
                                "chunk_size": 4000, "chunk_overlap": 200,
                                "content_base64": base64.b64encode(part_body.encode()).decode()}
                            r = client.post("/api/v1/documents/upload", headers=headers, json=payload, timeout=180)
                            if r.status_code != 201:
                                time.sleep(65)  # let the token-per-minute window drain, then retry once
                                r = client.post("/api/v1/documents/upload", headers=headers, json=payload, timeout=180)
                            if r.status_code == 201:
                                stats["docs_uploaded"] += 1
                                existing_docs.add(part_name)
                            else:
                                print(f"  doc upload failed ({r.status_code}): {part_name} {r.text[:120]}", file=sys.stderr)
                            # pace by size: embedding quota is tokens/minute, big docs
                            # nearly exhaust a minute's budget on their own
                            time.sleep(max(args.delay, len(part_body) / 2000))
                        else:
                            stats["docs_uploaded"] += 1

            if args.mode in ("memories", "both"):
                turns = sum(1 for m in iter_messages(conv) if message_text(m))
                if turns < args.min_messages:
                    stats["skipped_thin"] += 1
                    continue
                transcript = build_transcript(conv)
                if not transcript.strip():
                    stats["skipped_thin"] += 1
                    continue
                if args.dry_run:
                    print(f"  [dry-run] would distill: {title[:50]} ({turns} turns, {len(transcript)} chars)")
                    stats["convs_distilled"] += 1
                    continue
                distilled_state = set()
                if STATE_FILE.exists():
                    try:
                        distilled_state = set(json.loads(STATE_FILE.read_text()))
                    except Exception:
                        distilled_state = set()
                if i in distilled_state:
                    continue
                try:
                    facts = distill(client, api_key, transcript, sorted(existing_subjects))
                except Exception as exc:  # model errors must not kill the run
                    print(f"  distill failed for {title[:40]}: {exc}", file=sys.stderr)
                    continue  # not recorded as distilled; retried on the next run
                time.sleep(args.distill_delay)
                stats["convs_distilled"] += 1
                if not facts:
                    print(f"  no facts from: {title[:50]}", file=sys.stderr)
                all_created = True
                for fact in facts:
                    if fact["subject"] in existing_subjects:
                        continue
                    r = client.post("/api/v1/memory/items", headers=headers, json={
                        "subject": fact["subject"], "memory_type": fact["memory_type"],
                        "category": fact["category"], "content": fact["content"],
                        "source": IMPORT_SOURCE, "sensitivity": "internal", "confidence": 0.6})
                    if r.status_code == 201:
                        stats["candidates"] += 1
                        existing_subjects.add(fact["subject"])
                    else:
                        all_created = False
                        print(f"  memory create failed ({r.status_code}): {fact['subject'][:40]} {r.text[:120]}", file=sys.stderr)
                    time.sleep(args.delay)
                if all_created:
                    distilled_state.add(i)
                    try:
                        STATE_FILE.write_text(json.dumps(sorted(distilled_state)))
                    except Exception:
                        pass

    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
