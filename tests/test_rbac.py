"""Pengujian otomatis struktur DDL, seed dimensi, kepemilikan view, dan RBAC 4 role."""

from __future__ import annotations

import os
from pathlib import Path

import psycopg2
import pytest
from dotenv import load_dotenv
from psycopg2 import errors

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def _connect_as(role_name: str, password_env: str) -> psycopg2.extensions.connection:
    host = os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("POSTGRES_PORT", "5432").strip() or "5432")
    dbname = os.environ["POSTGRES_DB"].strip()
    password = os.environ[password_env].strip()
    return psycopg2.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=role_name,
        password=password,
    )


def test_schema_structure_seed_and_view_ownership() -> None:
    """Memastikan struktur kolom dim_date vs dim_day_type, jumlah seed, dan owner view mart."""
    conn = _connect_as("role_dba", "DBA_PW")
    try:
        with conn.cursor() as cur:
            # 1. Cek 5 schema tersedia
            cur.execute(
                """
                SELECT nspname
                FROM pg_namespace
                WHERE nspname IN ('raw', 'clean', 'dw', 'mart', 'audit')
                ORDER BY nspname;
                """
            )
            assert [r[0] for r in cur.fetchall()] == ["audit", "clean", "dw", "mart", "raw"]

            # 2. Pastikan holiday_name ada di dim_date dan holiday_status TIDAK ada di dim_date
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'dw' AND table_name = 'dim_date';
                """
            )
            dim_date_cols = {r[0] for r in cur.fetchall()}
            assert "holiday_name" in dim_date_cols
            assert "holiday_status" not in dim_date_cols

            # 3. Pastikan holiday_status ada di dim_day_type
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'dw' AND table_name = 'dim_day_type';
                """
            )
            dim_day_type_cols = {r[0] for r in cur.fetchall()}
            assert "holiday_status" in dim_day_type_cols
            assert "day_category" in dim_day_type_cols

            # 4. Pastikan seed dimensi sesuai target
            cur.execute("SELECT COUNT(*) FROM dw.dim_demography;")
            assert cur.fetchone()[0] == 16

            cur.execute("SELECT COUNT(*) FROM dw.dim_engagement_level;")
            assert cur.fetchone()[0] == 12

            cur.execute("SELECT COUNT(*) FROM dw.dim_day_type;")
            day_type_count = cur.fetchone()[0]
            assert 1 <= day_type_count <= 10

            # 5. Pastikan seluruh 4 view di schema mart dimiliki oleh role_dba
            cur.execute(
                """
                SELECT viewname, viewowner
                FROM pg_views
                WHERE schemaname = 'mart'
                ORDER BY viewname;
                """
            )
            views = cur.fetchall()
            assert views == [
                ("v_cross_channel_segment", "role_dba"),
                ("v_holiday_sales", "role_dba"),
                ("v_marketing_engagement_summary", "role_dba"),
                ("v_sales_performance", "role_dba"),
            ]
    finally:
        conn.close()


def test_role_dba_admin_privileges() -> None:
    """role_dba memiliki akses administrasi penuh termasuk DDL (diuji via ROLLBACK)."""
    conn = _connect_as("role_dba", "DBA_PW")
    try:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE raw._rbac_dba_probe (id INT PRIMARY KEY);")
            cur.execute("INSERT INTO raw._rbac_dba_probe (id) VALUES (1);")
            cur.execute("SELECT COUNT(*) FROM raw._rbac_dba_probe;")
            assert cur.fetchone()[0] == 1
        conn.rollback()
    finally:
        conn.close()


def test_role_bi_viewer_strict_isolation() -> None:
    """role_bi_viewer HANYA boleh SELECT mart.*, ditolak pada raw/clean/dw/audit dan operasi tulis."""
    conn = _connect_as("role_bi_viewer", "BI_VIEWER_PW")
    try:
        # 1. SELECT ke seluruh 4 view di mart WAJIB berhasil meski tidak punya akses ke dw.*
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM mart.v_sales_performance LIMIT 5;")
            assert len(cur.fetchall()) <= 5

            cur.execute("SELECT * FROM mart.v_holiday_sales LIMIT 5;")
            assert len(cur.fetchall()) <= 5

            cur.execute("SELECT COUNT(*) FROM mart.v_cross_channel_segment;")
            assert cur.fetchone()[0] == 16

            cur.execute("SELECT COALESCE(SUM(ads_user_count), 0) FROM mart.v_marketing_engagement_summary;")
            assert cur.fetchone()[0] in (0, 10_000)
        conn.rollback()

        # 2. Ditolak akses langsung ke raw, clean, dw, audit
        forbidden_reads = [
            "SELECT * FROM raw.stg_sales_raw LIMIT 1;",
            "SELECT * FROM clean.clean_sales LIMIT 1;",
            "SELECT * FROM dw.fact_sales LIMIT 1;",
            "SELECT * FROM dw.dim_demography LIMIT 1;",
            "SELECT * FROM audit.etl_run_log LIMIT 1;",
        ]
        for query in forbidden_reads:
            with pytest.raises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute(query)
            conn.rollback()

        # 3. Ditolak membuat objek di schema mart maupun public
        for ddl in [
            "CREATE TABLE mart._forbidden_probe (id INT);",
            "CREATE TABLE public._forbidden_probe (id INT);",
        ]:
            with pytest.raises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute(ddl)
            conn.rollback()
    finally:
        conn.close()


def test_role_data_analyst_read_only_dw_and_mart() -> None:
    """role_data_analyst hanya boleh SELECT pada dw.* dan mart.*, ditolak di raw/clean/audit & tulis."""
    conn = _connect_as("role_data_analyst", "DATA_ANALYST_PW")
    try:
        # 1. Boleh SELECT di dw dan mart
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM dw.dim_demography;")
            assert cur.fetchone()[0] == 16

            cur.execute("SELECT COUNT(*) FROM dw.dim_engagement_level;")
            assert cur.fetchone()[0] == 12

            cur.execute("SELECT COUNT(*) FROM mart.v_cross_channel_segment;")
            assert cur.fetchone()[0] == 16

            cur.execute("SELECT COALESCE(SUM(ads_user_count), 0) FROM mart.v_marketing_engagement_summary;")
            assert cur.fetchone()[0] in (0, 10_000)
        conn.rollback()

        # 2. Ditolak SELECT di raw, clean, audit
        for query in [
            "SELECT * FROM raw.stg_sales_raw LIMIT 1;",
            "SELECT * FROM clean.clean_sales LIMIT 1;",
            "SELECT * FROM audit.etl_run_log LIMIT 1;",
        ]:
            with pytest.raises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute(query)
            conn.rollback()

        # 3. Ditolak operasi tulis & DDL di dw
        for write_sql in [
            "INSERT INTO dw.dim_payment_method (payment_method_name) VALUES ('Cash');",
            "DELETE FROM dw.dim_demography WHERE demography_key = 1;",
            "TRUNCATE TABLE dw.fact_sales;",
            "CREATE TABLE dw._forbidden_analyst_tbl (id INT);",
        ]:
            with pytest.raises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute(write_sql)
            conn.rollback()
    finally:
        conn.close()


def test_role_etl_pipeline_dml_truncate_sequences_no_ddl() -> None:
    """role_etl_pipeline bisa DML, TRUNCATE, dan sequence di raw/clean/dw/audit, tetapi ditolak DDL & mart."""
    conn = _connect_as("role_etl_pipeline", "ETL_PIPELINE_PW")
    try:
        # 1. Uji INSERT (sequence BIGSERIAL), SELECT, UPDATE, DELETE, dan TRUNCATE via transaksi + ROLLBACK
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO raw.stg_sales_raw (invoice_no, customer_id, _source_file)
                VALUES ('INV-TEST-1', 'CUST-TEST-1', 'pytest_probe')
                RETURNING raw_sales_id;
                """
            )
            inserted_id = cur.fetchone()[0]
            assert inserted_id >= 1

            cur.execute(
                "UPDATE raw.stg_sales_raw SET quantity = '2' WHERE raw_sales_id = %s;",
                (inserted_id,),
            )
            cur.execute(
                "DELETE FROM raw.stg_sales_raw WHERE raw_sales_id = %s;",
                (inserted_id,),
            )
            cur.execute("TRUNCATE TABLE raw.stg_sales_raw;")
            cur.execute("SELECT COUNT(*) FROM raw.stg_sales_raw;")
            assert cur.fetchone()[0] == 0

            # Uji TRUNCATE di clean dan dw juga diizinkan bagi role_etl_pipeline
            cur.execute("TRUNCATE TABLE clean.rejected_records;")
            cur.execute("TRUNCATE TABLE dw.fact_sales;")

            # Uji sequence & tulis di clean dan audit
            cur.execute(
                """
                INSERT INTO audit.etl_run_log (run_id, task_name, status)
                VALUES ('test-run-001', 'rbac_probe', 'SUCCESS')
                RETURNING log_id;
                """
            )
            assert cur.fetchone()[0] >= 1

            cur.execute(
                """
                INSERT INTO clean.rejected_records (source_table, rule_code, rejection_reason, raw_record)
                VALUES ('stg_sales_raw', 'CL-01', 'probe', '{"test": true}'::jsonb)
                RETURNING rejected_id;
                """
            )
            assert cur.fetchone()[0] >= 1

            # Uji SELECT sequence di dw
            cur.execute("SELECT last_value FROM dw.dim_demography_demography_key_seq;")
            assert cur.fetchone()[0] >= 16
        conn.rollback()

        # 2. Ditolak DDL (CREATE TABLE / ALTER TABLE) dan akses ke schema mart
        for forbidden_sql in [
            "CREATE TABLE raw._etl_forbidden_ddl (id INT);",
            "CREATE TABLE dw._etl_forbidden_ddl (id INT);",
            "ALTER TABLE raw.stg_sales_raw ADD COLUMN _forbidden_col TEXT;",
            "SELECT * FROM mart.v_sales_performance LIMIT 1;",
            "SELECT * FROM mart.v_marketing_engagement_summary LIMIT 1;",
        ]:
            with pytest.raises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute(forbidden_sql)
            conn.rollback()
    finally:
        conn.close()
