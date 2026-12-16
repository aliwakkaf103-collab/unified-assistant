"""Conversation search: ranked text search over titles and message bodies.

Honest scope: this is NOT embedding search. Matching is normalized text matching (case-folded,
Arabic alef/ya/ta-marbuta variants folded) over titles and message content, scored by how many
query terms a message contains. When plain matching finds fewer than 3 conversations, one short
model call may expand the query with related keywords (same language) and the search is repeated
with the extra terms weighted lower. Any model failure silently keeps the plain results.
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from app.helpers import iso_ts

MAX_TERMS = 6
MIN_TERM_LEN = 2
SNIPPET_RADIUS = 60
CANDIDATE_LIMIT = 300
_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})
_TASHKEEL = re.compile("[\u064b-\u065f\u0670\u0640]")
_SPLIT = re.compile(r"[^\w]+", re.UNICODE)

# The same folding expressed in SQL (works on SQLite and PostgreSQL). Keep in sync with _FOLD.
_SQL_FOLDS = (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ٱ", "ا"), ("ى", "ي"), ("ة", "ه"))


def normalize(text: str) -> str:
    """Length-preserving fold (so match offsets map back onto the original text)."""
    return str(text or "").lower().translate(_FOLD)


def sql_norm(column: str) -> str:
    expr = f"LOWER({column})"
    for src, dst in _SQL_FOLDS:
        expr = f"REPLACE({expr}, '{src}', '{dst}')"
    return expr


def tokenize(query: str) -> list[str]:
    cleaned = _TASHKEEL.sub("", normalize(query))
    out: list[str] = []
    for part in _SPLIT.split(cleaned):
        if len(part) >= MIN_TERM_LEN and part not in out:
            out.append(part)
    return out[:MAX_TERMS]


def escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def find_marks(text: str, terms: list[str]) -> list[list[int]]:
    norm = normalize(text)
    spans: list[list[int]] = []
    for term in terms:
        start = 0
        while term:
            idx = norm.find(term, start)
            if idx < 0:
                break
            spans.append([idx, idx + len(term)])
            start = idx + len(term)
    spans.sort()
    merged: list[list[int]] = []
    for s, e in spans:
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return merged


def make_snippet(content: str, terms: list[str]) -> tuple[str, list[list[int]]]:
    """Return a one-line snippet around the first match and the highlight spans inside that snippet."""
    flat = re.sub(r"\s+", " ", str(content or "")).strip()
    marks = find_marks(flat, terms)
    if not marks:
        return flat[: SNIPPET_RADIUS * 2], []
    first = marks[0][0]
    start = max(0, first - SNIPPET_RADIUS)
    end = min(len(flat), first + SNIPPET_RADIUS * 2)
    snippet = flat[start:end]
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(flat) else ""
    shifted = [[s - start + len(prefix), e - start + len(prefix)] for s, e in marks if s >= start and e <= end]
    return prefix + snippet + suffix, shifted


def _fetch(conn: Any, tenant_id: str, project_id: str | None, terms: list[str]) -> tuple[list[dict], list[dict]]:
    like = [f"%{escape_like(t)}%" for t in terms]
    proj_sql = " AND c.project_id = ?" if project_id else ""
    msg_where = " OR ".join(f"{sql_norm('m.content')} LIKE ? ESCAPE '\\'" for _ in terms)
    params: list[Any] = [tenant_id]
    if project_id:
        params.append(project_id)
    params.extend(like)
    params.append(CANDIDATE_LIMIT)
    msgs = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT m.id AS message_id, m.conversation_id, m.sequence_no, m.content, m.created_at,
                   c.title, c.project_id
            FROM messages m JOIN conversations c ON c.id = m.conversation_id AND c.tenant_id = m.tenant_id
            WHERE m.tenant_id = ?{proj_sql} AND c.deleted_at IS NULL AND ({msg_where})
            ORDER BY m.created_at DESC LIMIT ?
            """,  # nosec B608 - fixed fragments and placeholders only; every value is a bound parameter
            params,
        ).fetchall()
    ]
    title_where = " OR ".join(f"{sql_norm('c.title')} LIKE ? ESCAPE '\\'" for _ in terms)
    tparams: list[Any] = [tenant_id]
    if project_id:
        tparams.append(project_id)
    tparams.extend(like)
    tparams.append(CANDIDATE_LIMIT)
    titles = [
        dict(r)
        for r in conn.execute(
            f"""
            SELECT c.id AS conversation_id, c.title, c.project_id, c.created_at
            FROM conversations c
            WHERE c.tenant_id = ?{proj_sql} AND c.deleted_at IS NULL AND ({title_where})
            ORDER BY c.created_at DESC LIMIT ?
            """,  # nosec B608 - fixed fragments and placeholders only; every value is a bound parameter
            tparams,
        ).fetchall()
    ]
    return msgs, titles


def _score(msgs: list[dict], titles: list[dict], terms: list[str], weight: float, acc: dict[str, dict]) -> None:
    for row in titles:
        entry = acc.setdefault(row["conversation_id"], {"conversation_id": row["conversation_id"], "title": row["title"], "project_id": row["project_id"], "score": 0.0, "best": None, "title_match": False, "last_at": iso_ts(row.get("created_at"))})
        hits = sum(1 for t in terms if t in normalize(row["title"]))
        entry["score"] += weight * 5.0 * hits
        entry["title_match"] = True
    for row in msgs:
        norm = normalize(row["content"])
        hits = sum(1 for t in terms if t in norm)
        if not hits:
            continue
        entry = acc.setdefault(row["conversation_id"], {"conversation_id": row["conversation_id"], "title": row["title"], "project_id": row["project_id"], "score": 0.0, "best": None, "title_match": False, "last_at": iso_ts(row["created_at"])})
        msg_score = weight * (hits + (1.5 if hits == len(terms) else 0.0))
        entry["score"] += msg_score
        if entry["best"] is None or msg_score > entry["best"][0]:
            entry["best"] = (msg_score, row)
        entry["last_at"] = max(entry["last_at"], iso_ts(row["created_at"]))


def search_conversations(
    conn: Any,
    tenant_id: str,
    query: str,
    *,
    project_id: str | None = None,
    limit: int = 20,
    expand: Callable[[str], list[str]] | None = None,
) -> dict[str, Any]:
    terms = tokenize(query)
    if not terms:
        return {"items": [], "mode": "text", "terms": []}
    acc: dict[str, dict] = {}
    msgs, titles = _fetch(conn, tenant_id, project_id, terms)
    _score(msgs, titles, terms, 1.0, acc)
    mode = "text"
    all_terms = list(terms)
    if len(acc) < 3 and expand is not None:
        try:
            extra = [t for t in (tokenize(" ".join(expand(query))) if expand else []) if t not in terms][:MAX_TERMS]
        except Exception:
            extra = []
        if extra:
            msgs2, titles2 = _fetch(conn, tenant_id, project_id, extra)
            _score(msgs2, titles2, extra, 0.5, acc)
            all_terms += extra
            mode = "text+ai"
    items = []
    for entry in sorted(acc.values(), key=lambda e: (e["score"], e["last_at"]), reverse=True)[:limit]:
        best = entry["best"][1] if entry["best"] else None
        if best:
            snippet, marks = make_snippet(best["content"], all_terms)
        else:
            snippet, marks = "", []
        items.append(
            {
                "conversation_id": entry["conversation_id"],
                "title": entry["title"],
                "project_id": entry["project_id"],
                "snippet": snippet,
                "marks": marks,
                "message_id": best["message_id"] if best else None,
                "sequence_no": best["sequence_no"] if best else None,
                "title_match": entry["title_match"],
                "score": round(entry["score"], 2),
            }
        )
    return {"items": items, "mode": mode, "terms": all_terms}


def parse_expansion(text: str) -> list[str]:
    """Parse the model's keyword list (JSON array or comma/newline separated)."""
    raw = str(text or "")
    start, end = raw.find("["), raw.rfind("]")
    if start != -1 and end > start:
        try:
            data = json.loads(raw[start : end + 1])
            if isinstance(data, list):
                return [str(x) for x in data][:MAX_TERMS]
        except (ValueError, TypeError):
            pass
    return [p.strip() for p in re.split(r"[,\n،]", raw) if p.strip()][:MAX_TERMS]


EXPAND_PROMPT = (
    "المستخدم يبحث في محادثاته القديمة. أعطني حتى 6 كلمات مفتاحية قريبة بالمعنى من استعلامه (مرادفات أو كلمات مرتبطة)، "
    "بنفس لغة الاستعلام، كمصفوفة JSON فقط. "
    "The user searches their old chats. Give up to 6 related keywords (synonyms/related words) in the query's language, as a JSON array only."
)
