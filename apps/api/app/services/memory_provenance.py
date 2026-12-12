"""E07 Source provenance display: turn a memory row's raw source/provenance into a short Arabic/English label."""

from __future__ import annotations

from typing import Any

from app.helpers import parse_json_field

_SOURCE_LABELS = {
    "chat": ("من المحادثة", "From chat"),
    "chatgpt-import": ("مستورد من ChatGPT", "Imported from ChatGPT"),
    "user-correction": ("تصحيح منك", "Corrected by you"),
    "manual": ("أضفته يدويا", "Added manually"),
    "document": ("من مستند", "From a document"),
}


def describe_provenance(row: dict[str, Any], *, lang: str = "ar") -> dict[str, Any]:
    idx = 0 if lang == "ar" else 1
    source = str(row.get("source") or "unknown")
    label = _SOURCE_LABELS.get(source, (source, source))[idx]
    prov = parse_json_field(row.get("provenance"), default={}) or {}
    notes: list[str] = []
    auto = prov.get("auto_curation") if isinstance(prov, dict) else None
    if isinstance(auto, dict) and auto.get("decision"):
        notes.append(("قرار تلقائي: " if idx == 0 else "Auto decision: ") + f"{auto['decision']} ({auto.get('reason', '')})")
    corr = prov.get("correction") if isinstance(prov, dict) else None
    if isinstance(corr, dict) and corr.get("of"):
        notes.append(("يصحح العنصر " if idx == 0 else "Corrects item ") + str(corr["of"]))
    if row.get("supersedes_id") and not corr:
        notes.append(("يحل محل " if idx == 0 else "Replaces ") + str(row["supersedes_id"]))
    return {"source": source, "label": label, "notes": notes,
            "confidence_pct": int(round(float(row.get("confidence") or 0) * 100))}
