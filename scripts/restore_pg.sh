#!/usr/bin/env bash
# ============================================================================
# scripts/restore_pg.sh
# Memulihkan database Data Warehouse dari berkas dump di backups/,
# menyinkronkan ulang 4 role RBAC (scripts/init_roles.py), dan menjalankan
# validasi sql/validation/reconciliation.sql hingga seluruhnya PASS.
#
# Penggunaan:
#   bash scripts/restore_pg.sh [path/ke/berkas.dump]
#   (Jika argumen dikosongkan, otomatis memakai berkas .dump terbaru di backups/)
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

if [ -x "$PROJECT_ROOT/.venv/Scripts/python.exe" ]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/Scripts/python.exe"
elif [ -x "$PROJECT_ROOT/.venv/bin/python" ]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
else
    PYTHON_BIN="python3"
fi

set -a
eval "$(tr -d '\r' < "$ENV_FILE" | grep -E '^[A-Za-z_][A-Za-z0-9_]*=')"
set +a

if [ $# -ge 1 ] && [ -n "$1" ]; then
    BACKUP_FILE="$1"
else
    BACKUP_FILE="$(ls -1t "$BACKUP_DIR"/pacifica_dw_*.dump 2>/dev/null | head -n 1 || true)"
fi

if [ -z "${BACKUP_FILE}" ] || [ ! -f "${BACKUP_FILE}" ]; then
    echo "[ERROR] Berkas backup .dump tidak ditemukan. Jalankan scripts/backup_pg.sh terlebih dahulu." >&2
    exit 1
fi

echo "[RESTORE] Menggunakan berkas backup: ${BACKUP_FILE}"

# 1. Pastikan ke-4 role cluster tersedia sebelum pg_restore (penting bila restore ke instance baru)
cd "$PROJECT_ROOT"
"$PYTHON_BIN" - <<'PYEOF'
import os
import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql

load_dotenv(".env")
conn = psycopg2.connect(
    host=os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1",
    port=int(os.getenv("POSTGRES_PORT", "5432").strip() or "5432"),
    dbname=os.environ["POSTGRES_DB"].strip(),
    user=os.environ["POSTGRES_USER"].strip(),
    password=os.environ["POSTGRES_PASSWORD"].strip(),
)
conn.autocommit = True
with conn.cursor() as cur:
    for rname, pw_env in [
        ("role_dba", "DBA_PW"),
        ("role_etl_pipeline", "ETL_PIPELINE_PW"),
        ("role_data_analyst", "DATA_ANALYST_PW"),
        ("role_bi_viewer", "BI_VIEWER_PW"),
    ]:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (rname,))
        if cur.fetchone() is None:
            cur.execute(
                sql.SQL("CREATE ROLE {r} WITH LOGIN PASSWORD {p} NOSUPERUSER;").format(
                    r=sql.Identifier(rname),
                    p=sql.Literal(os.environ[pw_env].strip()),
                )
            )
conn.close()
PYEOF

# 2. Salin dump ke container dan jalankan pg_restore secara bersih
CONTAINER_TMP="/tmp/pacifica_restore_target.dump"
# docker.exe di Windows tidak memahami path gaya Git Bash (/c/Users/...), konversi bila cygpath tersedia
if command -v cygpath >/dev/null 2>&1; then
    NATIVE_BACKUP_FILE="$(cygpath -w "${BACKUP_FILE}")"
else
    NATIVE_BACKUP_FILE="${BACKUP_FILE}"
fi
docker cp "${NATIVE_BACKUP_FILE}" "${CONTAINER_NAME}:${CONTAINER_TMP}"

echo "[RESTORE] Menjalankan pg_restore ke database '${POSTGRES_DB}'..."
docker exec -e PGPASSWORD="${POSTGRES_PASSWORD}" "${CONTAINER_NAME}" \
    pg_restore -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    --clean --if-exists --single-transaction --exit-on-error "${CONTAINER_TMP}"

docker exec "${CONTAINER_NAME}" rm -f "${CONTAINER_TMP}"

# 3. Sinkronkan ulang password, ownership role_dba, dan grants least-privilege
echo "[RESTORE] Menyinkronkan kembali konfigurasi RBAC 4 role..."
"$PYTHON_BIN" scripts/init_roles.py

# 4. Jalankan validasi rekonsiliasi penuh pasca-restore
echo "[RESTORE] Menjalankan verifikasi sql/validation/reconciliation.sql..."
"$PYTHON_BIN" - <<'PYEOF'
import sys
from pathlib import Path
from etl.utils.db import get_connection

sql_text = Path("sql/validation/reconciliation.sql").read_text(encoding="utf-8")
conn = get_connection("role_dba")
try:
    with conn.cursor() as cur:
        cur.execute(sql_text)
        rows = cur.fetchall()
finally:
    conn.close()

failed = 0
for check_id, check_name, expected_val, actual_val, diff_val, status in rows:
    print(f"  [{status}] #{check_id} {check_name} | expected={expected_val} | actual={actual_val} | diff={diff_val}")
    if status != "PASS":
        failed += 1

if failed > 0:
    print(f"[ERROR] {failed} pemeriksaan rekonsiliasi GAGAL pasca-restore!", file=sys.stderr)
    sys.exit(1)
print("[RESTORE] Seluruh 9 pemeriksaan rekonsiliasi LULUS 100% (PASS).")
PYEOF
