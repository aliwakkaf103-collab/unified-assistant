from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps/web/src"


def test_web_marks_read_and_renders_badge():
    s = (SRC / "screens/ConversationsScreen.tsx").read_text()
    assert "/read`" in s and "conv-unread" in s and "unread_count" in s
    assert "unreadLabel" in (SRC / "i18n/translations.ts").read_text()


def test_migration_is_additive_with_rls():
    m = (ROOT / "migrations/versions/0019_conversation_reads.py").read_text()
    assert 'down_revision = "0018_chat_attachments_rls"' in m
    assert "CREATE TABLE IF NOT EXISTS conversation_reads" in m and "tenant_isolation" in m
    assert "ALTER TABLE conversations" not in m
