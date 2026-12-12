"""Multi-agent op 6: role presets (planner, researcher, writer, reviewer).

A preset is a static, code-owned template. Cloning one creates an ordinary DRAFT
agent definition in the caller's project (it still needs the normal approval step
before an instance can be launched). Tool lists are limited to tools that exist in
the worker AGENT_CATALOG / ProductionToolGateway, and no preset can send anything
outside the platform.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

PRESET_VERSION = 1

# Plain MSA placeholders: Levantine/final wording to be confirmed by the owner.
_PRESETS: dict[str, dict[str, Any]] = {
    "planner": {
        "name_en": "Planner",
        "name_ar": "المخطِّط",
        "description_en": "Breaks a goal into ordered steps with dependencies.",
        "description_ar": "يقسّم الهدف إلى خطوات مرتبة مع تحديد الاعتماديات.",
        "capabilities": ["knowledge_search", "document_reader"],
        "max_autonomy_level": 2,
        "instructions": "Break the goal into small ordered steps. State dependencies between steps. Do not execute steps.",
    },
    "researcher": {
        "name_en": "Researcher",
        "name_ar": "الباحث",
        "description_en": "Gathers and summarizes sources with attribution.",
        "description_ar": "يجمع المصادر ويلخّصها مع الإسناد.",
        "capabilities": ["knowledge_search", "document_reader"],
        "max_autonomy_level": 2,
        "instructions": "Collect relevant sources, summarize them, and cite where each claim came from.",
    },
    "writer": {
        "name_en": "Writer",
        "name_ar": "الكاتب",
        "description_en": "Drafts text from research notes. Never sends anything externally.",
        "description_ar": "يصوغ النصوص من ملاحظات البحث ولا يرسل شيئاً إلى الخارج.",
        "capabilities": ["knowledge_search"],
        "max_autonomy_level": 2,
        "instructions": "Draft clear text from the provided notes. Output drafts only; never send externally.",
    },
    "reviewer": {
        "name_en": "Reviewer",
        "name_ar": "المراجع",
        "description_en": "Checks another agent's output for errors and gaps.",
        "description_ar": "يراجع مخرجات وكيل آخر بحثاً عن الأخطاء والنواقص.",
        "capabilities": ["knowledge_search", "document_reader", "calculator"],
        "max_autonomy_level": 1,
        "instructions": "Check the output against the goal and sources. List errors and gaps. Do not rewrite the work.",
    },
}

PRESET_ROLES: tuple[str, ...] = tuple(_PRESETS)


class PresetCloneRequest(BaseModel):
    project_id: str
    key: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=1, max_length=200)


def list_presets() -> list[dict[str, Any]]:
    return [
        {
            "role": role,
            **{k: v for k, v in p.items() if k != "instructions"},
            "preset_version": PRESET_VERSION,
        }
        for role, p in _PRESETS.items()
    ]


def preset_definition_fields(role: str) -> dict[str, Any] | None:
    """Fields for AgentDefinitionCreateRequest (without project_id/key/name), or None if unknown."""
    p = _PRESETS.get(role)
    if p is None:
        return None
    return {
        "profile": {
            "preset": role,
            "preset_version": PRESET_VERSION,
            "instructions": p["instructions"],
            "description_en": p["description_en"],
            "description_ar": p["description_ar"],
        },
        "capabilities": list(p["capabilities"]),
        "policies": {"allowed_tools": list(p["capabilities"]), "external_send": "never"},
        "max_autonomy_level": p["max_autonomy_level"],
    }


def preset_default_name(role: str) -> str:
    p = _PRESETS[role]
    return f"{p['name_en']} / {p['name_ar']}"
