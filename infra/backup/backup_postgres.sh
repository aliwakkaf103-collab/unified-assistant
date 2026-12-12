#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/backups/postgres}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TARGET_DB="${POSTGRES_DB:-ai_platform}"
BACKUP_FILE="${BACKUP_DIR}/${TARGET_DB}_${TIMESTAMP}.dump"

: "${DATABASE_URL:?DATABASE_URL must be set}"
mkdir -p "${BACKUP_DIR}"

echo "[backup] Starting pg_dump for ${TARGET_DB}..."
pg_dump --format=custom --no-owner --no-privileges --dbname="${DATABASE_URL}" --file="${BACKUP_FILE}"
sha256sum "${BACKUP_FILE}" > "${BACKUP_FILE}.sha256"

echo "[backup] Verifying archive readability..."
pg_restore --list "${BACKUP_FILE}" >/dev/null

echo "[backup] Pruning backups older than ${RETENTION_DAYS} days..."
find "${BACKUP_DIR}" -type f -name "*.dump*" -mtime "+${RETENTION_DAYS}" -delete

echo "[backup] Completed: ${BACKUP_FILE}"
