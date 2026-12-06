"""Inisialisasi idempotent 4 role teknis RBAC dan penerapan sql/90_roles.sql.

Membaca kredensial dari berkas .env tanpa menyimpan password di dalam kode/SQL.
"""

from __future__ import annotations

import os
from pathlib import Path

import psycopg2
from dotenv import load_dotenv
from psycopg2 import sql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ROLES_SQL_PATH = PROJECT_ROOT / "sql" / "90_roles.sql"


def _require_env(name: str) -> str:
    val = os.getenv(name, "").strip()
    if not val:
        raise RuntimeError(f"Variabel environment wajib '{name}' belum diisi di .env")
    return val


def init_roles() -> None:
    """Membuat/memperbarui 4 role teknis dan menerapkan hak akses least-privilege."""
    load_dotenv(PROJECT_ROOT / ".env")

    pg_host = os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1"
    pg_port = int(os.getenv("POSTGRES_PORT", "5432").strip() or "5432")
    pg_db = _require_env("POSTGRES_DB")
    pg_user = _require_env("POSTGRES_USER")
    pg_password = _require_env("POSTGRES_PASSWORD")

    role_specs = [
        ("role_dba", _require_env("DBA_PW"), "CREATEDB CREATEROLE"),
        ("role_etl_pipeline", _require_env("ETL_PIPELINE_PW"), "NOCREATEDB NOCREATEROLE"),
        ("role_data_analyst", _require_env("DATA_ANALYST_PW"), "NOCREATEDB NOCREATEROLE"),
        ("role_bi_viewer", _require_env("BI_VIEWER_PW"), "NOCREATEDB NOCREATEROLE"),
    ]

    if not ROLES_SQL_PATH.exists():
        raise FileNotFoundError(f"Berkas SQL RBAC tidak ditemukan: {ROLES_SQL_PATH}")

    conn = psycopg2.connect(
        host=pg_host,
        port=pg_port,
        dbname=pg_db,
        user=pg_user,
        password=pg_password,
    )
    conn.autocommit = True

    try:
        with conn.cursor() as cur:
            for role_name, role_pw, extra_opts in role_specs:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
                exists = cur.fetchone() is not None

                action = "ALTER ROLE" if exists else "CREATE ROLE"
                stmt = sql.SQL(
                    f"{action} {{role}} WITH LOGIN PASSWORD {{pw}} "
                    f"NOSUPERUSER {extra_opts} NOREPLICATION NOBYPASSRLS"
                ).format(
                    role=sql.Identifier(role_name),
                    pw=sql.Literal(role_pw),
                )
                cur.execute(stmt)
                status_str = "updated" if exists else "created"
                print(f"[RBAC] Role '{role_name}' {status_str}.")

            roles_sql = ROLES_SQL_PATH.read_text(encoding="utf-8")
            cur.execute(roles_sql)
            print(f"[RBAC] Grants & ownership applied from {ROLES_SQL_PATH.name}.")
    finally:
        conn.close()


if __name__ == "__main__":
    init_roles()
