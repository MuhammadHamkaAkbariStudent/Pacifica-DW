"""Otomasi setup schema, tabel, seed dimensi, view Data Mart, dan RBAC PostgreSQL 18."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psycopg2
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.init_roles import init_roles  # noqa: E402

DDL_FILES = [
    "00_schemas.sql",
    "10_raw.sql",
    "20_clean.sql",
    "30_dw.sql",
    "35_seed_dimensions.sql",
    "40_mart.sql",
]


def _wait_for_postgres(
    host: str,
    port: int,
    dbname: str,
    user: str,
    password: str,
    max_attempts: int = 15,
    delay_sec: float = 2.0,
) -> psycopg2.extensions.connection:
    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            conn = psycopg2.connect(
                host=host,
                port=port,
                dbname=dbname,
                user=user,
                password=password,
            )
            return conn
        except psycopg2.OperationalError as exc:
            last_err = exc
            print(f"[DB] Menunggu PostgreSQL siap ({attempt}/{max_attempts})...")
            time.sleep(delay_sec)
    raise RuntimeError(f"Gagal terhubung ke PostgreSQL setelah {max_attempts} percobaan: {last_err}")


def setup_database() -> None:
    load_dotenv(PROJECT_ROOT / ".env")

    pg_host = os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1"
    pg_port = int(os.getenv("POSTGRES_PORT", "5432").strip() or "5432")
    pg_db = os.getenv("POSTGRES_DB", "").strip()
    pg_user = os.getenv("POSTGRES_USER", "").strip()
    pg_password = os.getenv("POSTGRES_PASSWORD", "").strip()

    if not all([pg_db, pg_user, pg_password]):
        raise RuntimeError("POSTGRES_DB, POSTGRES_USER, dan POSTGRES_PASSWORD wajib terisi di .env")

    sql_dir = PROJECT_ROOT / "sql"
    conn = _wait_for_postgres(pg_host, pg_port, pg_db, pg_user, pg_password)

    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                pg_version = cur.fetchone()[0]
                print(f"[DB] Terhubung ke: {pg_version}")

                for filename in DDL_FILES:
                    sql_path = sql_dir / filename
                    if not sql_path.exists():
                        raise FileNotFoundError(f"Berkas DDL tidak ditemukan: {sql_path}")
                    sql_text = sql_path.read_text(encoding="utf-8")
                    cur.execute(sql_text)
                    print(f"[DDL] Berhasil menerapkan {filename}")
    finally:
        conn.close()

    # Terapkan pembuatan 4 role + ownership role_dba + grants least privilege
    init_roles()

    # Verifikasi ringkas hasil setup
    verify_conn = psycopg2.connect(
        host=pg_host,
        port=pg_port,
        dbname=pg_db,
        user=pg_user,
        password=pg_password,
    )
    try:
        with verify_conn.cursor() as cur:
            cur.execute(
                """
                SELECT nspname
                FROM pg_namespace
                WHERE nspname IN ('raw', 'clean', 'dw', 'mart', 'audit')
                ORDER BY nspname;
                """
            )
            schemas = [r[0] for r in cur.fetchall()]

            cur.execute(
                """
                SELECT schemaname, COUNT(*)
                FROM pg_tables
                WHERE schemaname IN ('raw', 'clean', 'dw', 'audit')
                GROUP BY schemaname
                ORDER BY schemaname;
                """
            )
            table_counts = dict(cur.fetchall())

            cur.execute(
                """
                SELECT viewname, viewowner
                FROM pg_views
                WHERE schemaname = 'mart'
                ORDER BY viewname;
                """
            )
            views = cur.fetchall()

            cur.execute("SELECT COUNT(*) FROM dw.dim_demography;")
            n_demo = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dw.dim_engagement_level;")
            n_eng = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM dw.dim_day_type;")
            n_day = cur.fetchone()[0]

            print("\n=== RINGKASAN VERIFIKASI SETUP DB ===")
            print(f"Schemas (5)         : {schemas}")
            print(f"Table counts        : {table_counts}")
            print(f"Mart views & owners : {views}")
            print(
                f"Seed row counts     : dim_demography={n_demo}, "
                f"dim_engagement_level={n_eng}, dim_day_type={n_day}"
            )
    finally:
        verify_conn.close()


if __name__ == "__main__":
    setup_database()
