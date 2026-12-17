# `scripts/backup_export.py`

Private operator export of allowlisted database content. It is not a tenant deliverable, user-facing export, or relational restore tool.

```sh
python scripts/backup_export.py OUTPUT.json --database EXPECTED_NAME_OR_PATH --tenant TENANT_UUID
python scripts/backup_export.py OUTPUT.json --database EXPECTED_NAME_OR_PATH --all-tenants
```

- `--tenant` requires exactly one UUID for an existing tenant. It exports that `tenants` row, `users.id` only for active users with active membership, and the corresponding active membership records. It excludes global contacts and contact tags even for shared members. Other allowlisted rows are selected by `tenant_id` and can contain sensitive content or references to former members. Do not distribute the file to a tenant or hand it to a caller as an account export.
- `--all-tenants` explicitly requests the database-wide operator archive, including allowlisted personal data. No scope is implied. Invalid, blank, duplicate or unknown tenant requests produce no archive.
- Set `DATABASE_URL` and verify the intended server or SQLite path before running. The CLI checks the selected database name or path, uses a single read-only snapshot, and on PostgreSQL uses only the fixed `public` schema. It checks the required tables and SELECT access before export. Use a separate, existing authorized backup login with CONNECT, USAGE and SELECT on the required objects, authorization to read forced-RLS rows, and no write or ownership rights. The runtime role is refused. Do not grant app credentials backup privileges. SQLite opens only an existing file in read-only mode; it is not a production option. Connection diagnostics do not print URLs or credentials.
- Supply a new filename in a private directory you own that is not group/world writable. The script writes a private temporary file, completes it, then publishes it atomically as mode `0600`. It syncs the containing directory and refuses to replace existing files or symlinks. After an abrupt process or host crash, inspect the trusted directory for a private `.backup-*` temporary file. Treat it as sensitive, never as a finished export, and remove it once you verify no writer is using it. Keep the archive out of git and in approved private storage.
- A successful export prints counts, not content. Exit `2` means the scope or backup role was refused; exit `1` means the database read or file creation failed. On any error, do not reuse an older file as if it were a new export.

The JSON format is `a30-backup/1`. Operational journals, credentials, derived document chunks, attachment binaries and embeddings are not included. For receipt recovery use the private PostgreSQL backup path and [Rex restore checks](../../rex-pilot-compose.md), not JSON export.
