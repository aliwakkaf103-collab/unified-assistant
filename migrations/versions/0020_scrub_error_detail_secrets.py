"""One-off scrub: redact API keys leaked into error_detail via upstream URLs.

Older embedding failures stored the upstream error verbatim, including the
request URL whose query string carried the provider API key (?key=...).
The API now scrubs secrets before persisting, but existing rows still hold
the old key. Replace any key=... query parameter with key=[redacted] in
error_detail on the tables that carry it, preserving the diagnostic
(HTTP status, quota message) while removing the secret.

error_detail is TEXT on some tables and JSONB (a plain JSON string) on
others, so the statements are built per table from information_schema and
skip any table whose column is absent.

Revision ID: 0020_scrub_error_detail_secrets
Revises: 0019_conversation_reads
"""
from __future__ import annotations

from alembic import op

revision = "0020_scrub_error_detail_secrets"
down_revision = "0019_conversation_reads"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        r"""
        DO $scrub$
        DECLARE
            t text;
            ct text;
        BEGIN
            FOREACH t IN ARRAY ARRAY['documents', 'tasks', 'skill_runs'] LOOP
                SELECT data_type INTO ct
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = t AND column_name = 'error_detail';
                IF ct = 'jsonb' THEN
                    EXECUTE 'UPDATE ' || quote_ident(t)
                        || ' SET error_detail = to_jsonb(regexp_replace(error_detail #>> ''{}'', ''key=[^&\s]+'', ''key=[redacted]'', ''g''))'
                        || ' WHERE error_detail #>> ''{}'' LIKE ''%key=%''';
                ELSIF ct IS NOT NULL THEN
                    EXECUTE 'UPDATE ' || quote_ident(t)
                        || ' SET error_detail = regexp_replace(error_detail, ''key=[^&\s]+'', ''key=[redacted]'', ''g'')'
                        || ' WHERE error_detail LIKE ''%key=%''';
                END IF;
            END LOOP;
        END
        $scrub$;
        """
    )


def downgrade() -> None:
    # Redaction is intentionally irreversible: the removed values were secrets.
    pass
