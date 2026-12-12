"""SOC response-action dropdown options must be localized.

The incident-response form rendered raw API values (revoke_session, block_ip,
...) as option labels in an otherwise localized screen.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "apps" / "web" / "src" / "screens" / "SocSecurityScreen.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"

KEYS = ["socActionPreserveEvidence", "socActionRevokeSessions", "socActionDisableAccount", "socActionIsolateDevice", "socActionRotateSecret"]
ACTIONS = ["preserve_evidence", "revoke_sessions", "disable_account", "isolate_device", "rotate_secret"]


def test_no_raw_response_action_labels():
    src = SCREEN.read_text(encoding="utf-8")
    for raw in [f">{a}<" for a in ACTIONS]:
        assert raw not in src


def test_action_keys_in_both_locales():
    t = TRANSLATIONS.read_text(encoding="utf-8")
    for k in KEYS:
        assert len(re.findall(rf"\b{k}:", t)) == 2, k


def test_label_map_covers_actions():
    src = SCREEN.read_text(encoding="utf-8")
    for v in ACTIONS:
        assert f'{v}: "socAction' in src


def test_web_actions_match_api_contract_pattern():
    """The form must only send what IncidentResponseProposeRequest accepts (else every proposal is a 422)."""
    contract = (ROOT / "packages" / "contracts" / "contracts" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r"class IncidentResponseProposeRequest.*?pattern=r\"\^\(([^)]*)\)\$\"", contract, re.S)
    assert m
    assert sorted(m.group(1).split("|")) == sorted(ACTIONS)
    src = SCREEN.read_text(encoding="utf-8")
    assert "SOC_RESPONSE_ACTIONS.map(" in src
    assert 'useState<string>("revoke_sessions")' in src
