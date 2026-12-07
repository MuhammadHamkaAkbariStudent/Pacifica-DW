#!/usr/bin/env bash
# ============================================================================
# scripts/backup_pg.sh
# Membuat backup terkompresi (pg_dump -Fc) dari database Data Warehouse
# ke direktori backups/ (di-gitignore) melalui container pacifica_postgres.
# ============================================================================
set -euo pipefail
export MSYS_NO_PATHCONV=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"
BACKUP_DIR="$PROJECT_ROOT/backups"
CONTAINER_NAME="${PG_CONTAINER_NAME:-pacifica_postgres}"

if [ ! -f "$ENV_FILE" ]; then
    echo "[ERROR] Berkas .env tidak ditemukan di $ENV_FILE" >&2
    exit 1
fi

set -a
# Hilangkan CR jika .env memiliki line-ending CRLF di Windows
eval "$(tr -d '\r' < "$ENV_FILE" | grep -E '^[A-Za-z_][A-Za-z0-9_]*=')"
set +a

mkdir -p "$BACKUP_DIR"

TIMESTAMP="$(date -u +"%Y%m%dT%H%M%SZ")"
DUMP_FILENAME="pacifica_dw_${TIMESTAMP}.dump"
CONTAINER_TMP="/tmp/${DUMP_FILENAME}"
HOST_BACKUP_PATH="${BACKUP_DIR}/${DUMP_FILENAME}"

echo "[BACKUP] Membuat dump database '${POSTGRES_DB}' dari container '${CONTAINER_NAME}'..."
docker exec -e PGPASSWORD="${POSTGRES_PASSWORD}" "${CONTAINER_NAME}" \
    pg_dump -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" -Fc -f "${CONTAINER_TMP}"

# docker.exe di Windows tidak memahami path gaya Git Bash (/c/Users/...), konversi bila cygpath tersedia
if command -v cygpath >/dev/null 2>&1; then
    NATIVE_BACKUP_PATH="$(cygpath -w "${HOST_BACKUP_PATH}")"
else
    NATIVE_BACKUP_PATH="${HOST_BACKUP_PATH}"
fi
docker cp "${CONTAINER_NAME}:${CONTAINER_TMP}" "${NATIVE_BACKUP_PATH}"
docker exec "${CONTAINER_NAME}" rm -f "${CONTAINER_TMP}"

FILE_SIZE="$(wc -c < "${HOST_BACKUP_PATH}" | tr -d ' ')"
echo "[BACKUP] Berhasil menyimpan backup (${FILE_SIZE} bytes) ke: ${HOST_BACKUP_PATH}"
