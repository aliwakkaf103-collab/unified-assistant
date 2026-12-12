"""Every approval action_type the API can produce has an AR/EN label in the web app."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = (ROOT / "apps" / "web" / "src" / "i18n" / "actionTypeLabel.ts").read_text(encoding="utf-8")


def _intent_types() -> set[str]:
    src = (ROOT / "packages" / "domain" / "domain" / "intent.py").read_text(encoding="utf-8")
    found = set(re.findall(r'^\s*\("([a-z_]+)", re\.compile', src, re.M))
    found |= set(re.findall(r'intent_type="([a-z_]+)"', src))
    found.add("general")
    return found


def test_intent_types_are_labelled():
    types = _intent_types()
    assert {"research", "code", "general"} <= types
    for t in types:
        assert re.search(rf'^\s*"?{t}"?: \{{', LABELS, re.M), t


def test_soc_response_types_are_labelled():
    src = (ROOT / "packages" / "contracts" / "contracts" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r"class IncidentResponseProposeRequest.*?pattern=r\"\^\(([^)]*)\)\$\"", src, re.S)
    assert m
    for t in m.group(1).split("|"):
        assert f'"soc.{t}"' in LABELS, t
