"""The account screen must show the workspace's name, not its raw tenant UUID.

/me already returns memberships with each tenant's name; the screen labeled
active_tenant_id (a UUID) as "Workspace name".
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "KnowledgeAndGovernanceScreens.tsx"


def test_workspace_name_resolved_from_memberships():
    src = SRC.read_text(encoding="utf-8")
    assert "activeWs?.name" in src, "active membership name is not used"
    i = src.find('t("workspaceName")')
    assert i != -1
    line_end = src.find("</p>", i)
    assert 'dir="ltr">{String(me?.active_tenant_id' not in src[i:line_end], "raw tenant UUID still labeled as workspace name"


def test_fallback_to_id_when_membership_missing():
    src = SRC.read_text(encoding="utf-8")
    assert "activeWs?.name || me?.active_tenant_id" in src
