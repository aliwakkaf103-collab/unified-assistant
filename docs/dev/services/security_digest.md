# Weekly security digest (`apps/api/app/services/security_digest.py`)

B10: aggregates the last 7 days of security-relevant signals into a
plain-text digest and emails it to the owner. One file, 137 lines.
Verified against main `0ac4617a` (2026-12-05).

## What it does

`build_weekly_digest` (`security_digest.py:31`) counts, over the trailing
7 days (`utc_after(hours=-24*7)`):

| Stat | Source |
|---|---|
| `tenants` | `tenants` with `status = 'active'` (`security_digest.py:44`). |
| `incidents_new`, `incidents_critical_high` | `security_incidents` per tenant (severity `high`/`critical` for the second), tenant-scoped sessions because of FORCE-RLS (`security_digest.py:53-64`). |
| `audit_events`, `auth_failures` | `audit_events` per tenant; failures are `action LIKE 'auth.%'` with `outcome != 'success'` (`security_digest.py:65-73`). |
| `mail_failures` | `mail_deliveries` with `status = 'failed'` — an owner-level table, read in a bare session (`security_digest.py:77-83`). |

Every count goes through `_safe_count` (`security_digest.py:23`), which
returns 0 on any error, and every per-tenant aggregation is wrapped so a
failing tenant is logged and skipped; the function never raises. The
digest body is fixed-format plain text (`security_digest.py:85-99`).

`send_weekly_digest(recipient=None)` (`security_digest.py:102`) builds
the digest and mails it through the transactional cascade
(`transactional_mail._send_with_channels` with `strict=False`). The
recipient is the argument, else `A30_DIGEST_TO`, else `A30_MAIL_FROM`
(`security_digest.py:107`); with none set it returns the digest with
`channel: "none"` and an explanatory `error`. A successful send also
writes a `mail_deliveries` row with `kind = 'security_digest'`
(`security_digest.py:122-131`); a logging failure there is a warning, not
an error.

## What calls it

`scripts/weekly_security_digest.py` on a weekly cron. The worker loop
does not run it.
