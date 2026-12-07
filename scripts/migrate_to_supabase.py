"""Migrasi idempotent schema dw + mart + data terverifikasi + role_bi_viewer ke Supabase.

Cara pakai:
    1. Isi kredensial Supabase (mode Session Pooler) di file `.env` lokal:
         SUPABASE_HOST=aws-0-ap-southeast-1.pooler.supabase.com
         SUPABASE_PORT=5432
         SUPABASE_DB=postgres
         SUPABASE_USER=postgres.<project_ref>
         SUPABASE_PASSWORD=<database_password_supabase>
         SUPABASE_PROJECT_REF=<project_ref>
    2. Pastikan PostgreSQL DW lokal berjalan (docker compose up -d postgres).
    3. Jalankan:
         .venv\\Scripts\\python.exe scripts/migrate_to_supabase.py

Catatan keamanan:
    - Tidak ada password yang ditulis di kode atau dicetak ke stdout.
    - Tidak menjalankan DROP TABLE / DROP SCHEMA.
    - Membuat/memperbarui role_bi_viewer dengan prinsip least privilege
      (hanya SELECT pada schema mart, ditolak pada schema dw).
"""

from __future__ import annotations

import os
import sys
from decimal import Decimal
from pathlib import Path
from typing import Iterable, Sequence

import psycopg2
from dotenv import load_dotenv
from psycopg2 import errors, sql
from psycopg2.extras import execute_values

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = PROJECT_ROOT / "sql"

EXPECTED_INVOICES = 99457
EXPECTED_SALES_AMOUNT = Decimal("68551365.91")
EXPECTED_DAILY_ROWS = 6376
EXPECTED_ADS_USERS = 10000
EXPECTED_DEMOGRAPHY_ROWS = 16
EXPECTED_ENGAGEMENT_BANDS = 12


def _require_env(name: str) -> str:
    val = os.getenv(name, "").strip()
    if not val:
        raise ValueError(f"Environment variable wajib belum diisi di .env: {name}")
    return val


def _resolve_project_ref(supabase_user: str) -> str:
    ref = os.getenv("SUPABASE_PROJECT_REF", "").strip()
    if ref:
        return ref
    if "." in supabase_user:
        return supabase_user.split(".", 1)[1].strip()
    raise ValueError(
        "SUPABASE_PROJECT_REF tidak ditemukan. Isi SUPABASE_PROJECT_REF di .env "
        "atau gunakan format Session Pooler SUPABASE_USER=postgres.<project_ref>."
    )


def _connect_local_dw():
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5433"))
    dbname = os.getenv("POSTGRES_DB", "dw_project")
    user = "role_data_analyst"
    password = os.getenv("DATA_ANALYST_PW", "").strip()
    if not password:
        user = "role_dba"
        password = _require_env("DBA_PW")

    return psycopg2.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        connect_timeout=10,
    )


def _connect_supabase(user: str, password: str):
    return psycopg2.connect(
        host=_require_env("SUPABASE_HOST"),
        port=int(os.getenv("SUPABASE_PORT", "5432")),
        dbname=os.getenv("SUPABASE_DB", "postgres"),
        user=user,
        password=password,
        sslmode="require",
        connect_timeout=15,
    )


def _fetch_table_rows(src_conn, table: str, columns: Sequence[str], order_by: str) -> list[tuple]:
    col_list = ", ".join(columns)
    with src_conn.cursor() as cur:
        cur.execute(f"SELECT {col_list} FROM {table} ORDER BY {order_by};")
        return cur.fetchall()


def _upsert_dimension(
    dst_conn,
    table: str,
    columns: Sequence[str],
    pk_col: str,
    rows: Iterable[tuple],
    serial_col: str | None = None,
) -> int:
    rows_list = list(rows)
    col_list = ", ".join(columns)
    update_cols = [c for c in columns if c != pk_col]
    update_clause = ", ".join(f"{c} = EXCLUDED.{c}" for c in update_cols)
    query = (
        f"INSERT INTO {table} ({col_list}) VALUES %s "
        f"ON CONFLICT ({pk_col}) DO UPDATE SET {update_clause};"
    )
    with dst_conn.cursor() as cur:
        execute_values(cur, query, rows_list, page_size=1000)
        if serial_col:
            cur.execute(
                f"SELECT setval(pg_get_serial_sequence(%s, %s), "
                f"COALESCE((SELECT MAX({serial_col}) FROM {table}), 1), true);",
                (table, serial_col),
            )
    return len(rows_list)


def _bulk_insert_fact(
    dst_conn,
    table: str,
    columns: Sequence[str],
    rows: list[tuple],
    serial_col: str,
    page_size: int = 5000,
) -> int:
    col_list = ", ".join(columns)
    query = f"INSERT INTO {table} ({col_list}) VALUES %s;"
    with dst_conn.cursor() as cur:
        execute_values(cur, query, rows, page_size=page_size)
        cur.execute(
            f"SELECT setval(pg_get_serial_sequence(%s, %s), "
            f"COALESCE((SELECT MAX({serial_col}) FROM {table}), 1), true);",
            (table, serial_col),
        )
    return len(rows)


def _apply_ddl_and_views(dst_conn) -> None:
    dw_sql = (SQL_DIR / "30_dw.sql").read_text(encoding="utf-8")
    mart_sql = (SQL_DIR / "40_mart.sql").read_text(encoding="utf-8")
    with dst_conn.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS dw;")
        cur.execute("CREATE SCHEMA IF NOT EXISTS mart;")
        cur.execute(dw_sql)
        cur.execute(mart_sql)
    dst_conn.commit()


def _configure_bi_viewer_role(dst_conn, bi_viewer_pw: str) -> None:
    with dst_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'role_bi_viewer';")
        exists = cur.fetchone() is not None
        if exists:
            cur.execute(
                sql.SQL("ALTER ROLE role_bi_viewer WITH LOGIN PASSWORD {pw};").format(
                    pw=sql.Literal(bi_viewer_pw)
                )
            )
        else:
            cur.execute(
                sql.SQL(
                    "CREATE ROLE role_bi_viewer WITH LOGIN PASSWORD {pw} "
                    "NOSUPERUSER NOCREATEDB NOCREATEROLE;"
                ).format(pw=sql.Literal(bi_viewer_pw))
            )

        # Least privilege: tolak semua akses langsung ke schema dw, izinkan SELECT pada mart saja
        cur.execute("REVOKE ALL ON SCHEMA dw FROM PUBLIC, role_bi_viewer;")
        cur.execute("REVOKE ALL ON ALL TABLES IN SCHEMA dw FROM PUBLIC, role_bi_viewer;")
        cur.execute("REVOKE ALL ON SCHEMA mart FROM PUBLIC;")
        cur.execute("REVOKE ALL ON ALL TABLES IN SCHEMA mart FROM PUBLIC;")
        cur.execute("GRANT USAGE ON SCHEMA mart TO role_bi_viewer;")
        cur.execute("GRANT SELECT ON ALL TABLES IN SCHEMA mart TO role_bi_viewer;")
        cur.execute(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA mart "
            "GRANT SELECT ON TABLES TO role_bi_viewer;"
        )
    dst_conn.commit()


def _verify_as_bi_viewer(project_ref: str, bi_viewer_pw: str) -> None:
    bi_user = f"role_bi_viewer.{project_ref}"
    print(f"[5/5] Memverifikasi rekonsiliasi & isolasi RBAC sebagai {bi_user} ...")
    with _connect_supabase(bi_user, bi_viewer_pw) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), SUM(sales_amount) FROM mart.v_sales_performance;")
            inv_cnt, sales_sum = cur.fetchone()
            assert inv_cnt == EXPECTED_INVOICES, f"v_sales_performance count={inv_cnt}"
            assert Decimal(str(sales_sum)) == EXPECTED_SALES_AMOUNT, (
                f"v_sales_performance sum={sales_sum}"
            )
            print(f"      PASS mart.v_sales_performance : {inv_cnt:,} faktur, ${sales_sum:,.2f}")

            cur.execute(
                "SELECT COUNT(*), SUM(total_invoices), SUM(total_sales_amount) "
                "FROM mart.v_holiday_sales;"
            )
            daily_rows, daily_inv, daily_sum = cur.fetchone()
            assert daily_rows == EXPECTED_DAILY_ROWS, f"v_holiday_sales rows={daily_rows}"
            assert daily_inv == EXPECTED_INVOICES, f"v_holiday_sales inv={daily_inv}"
            assert Decimal(str(daily_sum)) == EXPECTED_SALES_AMOUNT, (
                f"v_holiday_sales sum={daily_sum}"
            )
            print(
                f"      PASS mart.v_holiday_sales     : {daily_rows:,} baris dense, "
                f"${daily_sum:,.2f}"
            )

            cur.execute(
                "SELECT COUNT(*), SUM(ads_user_count) FROM mart.v_cross_channel_segment;"
            )
            seg_cnt, ads_cnt = cur.fetchone()
            assert seg_cnt == EXPECTED_DEMOGRAPHY_ROWS, f"v_cross_channel_segment rows={seg_cnt}"
            assert ads_cnt == EXPECTED_ADS_USERS, f"v_cross_channel_segment ads={ads_cnt}"
            print(
                f"      PASS mart.v_cross_channel_segment : {seg_cnt} segmen, "
                f"{ads_cnt:,} pengguna iklan"
            )

            cur.execute(
                "SELECT COUNT(DISTINCT engagement_level_key), SUM(ads_user_count) "
                "FROM mart.v_marketing_engagement_summary;"
            )
            band_cnt, mkt_ads_cnt = cur.fetchone()
            assert band_cnt == EXPECTED_ENGAGEMENT_BANDS, f"engagement bands={band_cnt}"
            assert mkt_ads_cnt == EXPECTED_ADS_USERS, f"engagement ads={mkt_ads_cnt}"
            print(
                f"      PASS mart.v_marketing_engagement_summary : {band_cnt} pita, "
                f"{mkt_ads_cnt:,} pengguna iklan"
            )

            # Uji isolasi RBAC: role_bi_viewer WAJIB ditolak membaca dw.fact_sales
            try:
                cur.execute("SELECT 1 FROM dw.fact_sales LIMIT 1;")
                raise AssertionError("RBAC GAGAL: role_bi_viewer bisa membaca dw.fact_sales!")
            except errors.InsufficientPrivilege:
                conn.rollback()
                print("      PASS Isolasi RBAC             : akses dw.fact_sales ditolak (42501)")


def _print_streamlit_secrets_template(project_ref: str) -> None:
    host = _require_env("SUPABASE_HOST")
    port = os.getenv("SUPABASE_PORT", "5432").strip() or "5432"
    dbname = os.getenv("SUPABASE_DB", "postgres").strip() or "postgres"
    print("\n" + "=" * 72)
    print("TEMPLATE STREAMLIT CLOUD SECRETS (tempel di Advanced settings -> Secrets)")
    print("=" * 72)
    print(f'POSTGRES_HOST = "{host}"')
    print(f'POSTGRES_PORT = "{port}"')
    print(f'POSTGRES_DB = "{dbname}"')
    print(f'POSTGRES_BI_USER = "role_bi_viewer.{project_ref}"')
    print('POSTGRES_SSLMODE = "require"')
    print('BI_VIEWER_PW = "<ISI_NILAI_BI_VIEWER_PW_DARI_FILE_.env_LOKAL>"')
    print("=" * 72)


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    supabase_user = _require_env("SUPABASE_USER")
    supabase_pw = _require_env("SUPABASE_PASSWORD")
    bi_viewer_pw = _require_env("BI_VIEWER_PW")
    project_ref = _resolve_project_ref(supabase_user)

    print("[1/5] Membuka koneksi ke PostgreSQL DW lokal & Supabase (Session Pooler) ...")
    with _connect_local_dw() as src_conn, _connect_supabase(supabase_user, supabase_pw) as dst_conn:
        print("[2/5] Menerapkan DDL schema dw & 4 views schema mart di Supabase ...")
        _apply_ddl_and_views(dst_conn)

        print("[3/5] Menyalin 6 tabel dimensi & 3 tabel fakta dari DW lokal ke Supabase ...")
        with dst_conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE dw.fact_sales, dw.fact_daily_sales, "
                "dw.fact_marketing_engagement;"
            )

        dimensions = [
            (
                "dw.dim_date",
                [
                    "date_key",
                    "full_date",
                    "year",
                    "quarter",
                    "month",
                    "month_name",
                    "day",
                    "day_of_week",
                    "day_name",
                    "is_weekend",
                    "holiday_name",
                ],
                "date_key",
                None,
            ),
            (
                "dw.dim_demography",
                ["demography_key", "gender", "age_group", "coverage_scope"],
                "demography_key",
                "demography_key",
            ),
            (
                "dw.dim_product_category",
                ["product_category_key", "category_name", "reference_unit_price"],
                "product_category_key",
                "product_category_key",
            ),
            (
                "dw.dim_payment_method",
                ["payment_method_key", "payment_method_name"],
                "payment_method_key",
                "payment_method_key",
            ),
            (
                "dw.dim_day_type",
                ["day_type_key", "holiday_status", "day_category"],
                "day_type_key",
                "day_type_key",
            ),
            (
                "dw.dim_engagement_level",
                ["engagement_level_key", "view_band", "click_band", "level_label"],
                "engagement_level_key",
                "engagement_level_key",
            ),
        ]

        for table, cols, pk_col, serial_col in dimensions:
            rows = _fetch_table_rows(src_conn, table, cols, pk_col)
            n = _upsert_dimension(dst_conn, table, cols, pk_col, rows, serial_col=serial_col)
            print(f"      -> {table:<30} : {n:>7,} baris")

        facts = [
            (
                "dw.fact_sales",
                [
                    "sales_key",
                    "date_key",
                    "demography_key",
                    "product_category_key",
                    "payment_method_key",
                    "day_type_key",
                    "invoice_no",
                    "customer_id",
                    "quantity",
                    "sales_amount",
                    "unit_price",
                ],
                "sales_key",
            ),
            (
                "dw.fact_daily_sales",
                [
                    "daily_sales_key",
                    "date_key",
                    "product_category_key",
                    "day_type_key",
                    "total_invoices",
                    "total_quantity",
                    "total_sales_amount",
                ],
                "daily_sales_key",
            ),
            (
                "dw.fact_marketing_engagement",
                [
                    "engagement_key",
                    "demography_key",
                    "engagement_level_key",
                    "user_id",
                    "ad_views_per_day",
                    "ad_clicks_per_day",
                    "purchase_conversion_rate",
                    "quality_flag",
                ],
                "engagement_key",
            ),
        ]

        for table, cols, serial_col in facts:
            rows = _fetch_table_rows(src_conn, table, cols, serial_col)
            n = _bulk_insert_fact(dst_conn, table, cols, rows, serial_col=serial_col)
            print(f"      -> {table:<30} : {n:>7,} baris")

        dst_conn.commit()

        print("[4/5] Mengonfigurasi role_bi_viewer (least privilege, mart-only) di Supabase ...")
        _configure_bi_viewer_role(dst_conn, bi_viewer_pw)

    _verify_as_bi_viewer(project_ref, bi_viewer_pw)
    _print_streamlit_secrets_template(project_ref)
    print("\nMigrasi ke Supabase SELESAI dan seluruh uji rekonsiliasi + RBAC PASS.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"\n[ERROR] Migrasi gagal: {exc}", file=sys.stderr)
        sys.exit(1)
