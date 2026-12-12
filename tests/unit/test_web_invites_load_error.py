from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_invite_list_load_failure_is_shown():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    i = s.index('"/admin/invites")\n      .then')
    assert "setInviteError(friendlyError(err))" in s[i:i + 250]
    assert ".catch(() => setInvites([]))" not in s
