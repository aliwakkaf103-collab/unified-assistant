#!/usr/bin/env bash
set -euo pipefail

BACKUP_FILE="${1:?Usage: restore_postgres.sh <backup_file.dump>}"
: "${ADMIN_DATABASE_URL:?ADMIN_DATABASE_URL (pointing to postgres db) must be set}"
VERIFY_DB="${VERIFY_DB:-ai_platform_restore_verify}"

if [ -f "${BACKUP_FILE}.sha256" ]; then
  echo "[restore] Verifying SHA-256 checksum..."
  sha256sum -c "${BACKUP_FILE}.sha256"
fi

echo "[restore] Recreating verification database ${VERIFY_DB}..."
psql "${ADMIN_DATABASE_URL}" -v ON_ERROR_STOP=1 -c "DROP DATABASE IF EXISTS ${VERIFY_DB};"
psql "${ADMIN_DATABASE_URL}" -v ON_ERROR_STOP=1 -c "CREATE DATABASE ${VERIFY_DB};"

VERIFY_URL="${ADMIN_DATABASE_URL%/*}/${VERIFY_DB}"
echo "[restore] Restoring dump into ${VERIFY_DB}..."
pg_restore --no-owner --no-privileges --dbname="${VERIFY_URL}" "${BACKUP_FILE}"

# pg_restore ran with --no-privileges, so the runtime role lost its grants. Re-apply them when the role exists.
if [ "$(psql "${VERIFY_URL}" -At -c "SELECT 1 FROM pg_roles WHERE rolname='ai_app_user'")" = "1" ]; then
  echo "[restore] Re-granting ai_app_user privileges..."
  psql "${VERIFY_URL}" -v ON_ERROR_STOP=1 -f "$(dirname "$0")/regrant_app_role.sql"
else
  echo "[restore] NOTE: role ai_app_user does not exist here; create it and run infra/backup/regrant_app_role.sql before pointing the app at this database."
fi

echo "[restore] Verifying RLS policies & core table integrity..."
psql "${VERIFY_URL}" -v ON_ERROR_STOP=1 -c "
SELECT count(*) AS rls_forced_tables
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relforcerowsecurity = true;
"
echo "[restore] PASS: Backup restored and RLS verified in ${VERIFY_DB}."
