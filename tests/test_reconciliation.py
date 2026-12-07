"""Pengujian integrasi rekonsiliasi DW (Bagian 7 BUILD_SPEC.md) dan verifikasi mart via role_bi_viewer."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from etl.utils.db import PROJECT_ROOT, get_connection

RECONCILIATION_SQL = PROJECT_ROOT / "sql" / "validation" / "reconciliation.sql"


def test_reconciliation_sql_all_pass_as_analyst() -> None:
    """Seluruh pemeriksaan pada sql/validation/reconciliation.sql wajib berstatus PASS."""
    sql_text = RECONCILIATION_SQL.read_text(encoding="utf-8")
    # role_etl_pipeline tidak membaca mart, sedangkan rekonsiliasi lintas raw..mart dijalankan oleh role_dba
    conn = get_connection("role_dba")
    try:
        with conn.cursor() as cur:
            cur.execute(sql_text)
            rows = cur.fetchall()
            assert len(rows) == 9
            failed = [r for r in rows if r[5] != "PASS"]
            assert failed == [], f"Terdapat pemeriksaan rekonsiliasi yang FAIL: {failed}"
    finally:
        conn.close()


def test_dw_exact_targets_and_ads_quality_flags() -> None:
    """Memverifikasi angka eksak 9 tabel DW dan distribusi 4 quality_flag iklan via role_data_analyst."""
    conn = get_connection("role_data_analyst")
    try:
        with conn.cursor() as cur:
            # 1. FACT_SALES
            cur.execute("SELECT COUNT(*), SUM(sales_amount) FROM dw.fact_sales;")
            fs_cnt, fs_sum = cur.fetchone()
            assert fs_cnt == 99_457
            assert fs_sum == Decimal("68551365.91")

            # 2. FACT_DAILY_SALES (dense zero-filled)
            cur.execute(
                """
                SELECT
                    COUNT(*),
                    COUNT(*) FILTER (WHERE total_invoices = 0 AND total_sales_amount = 0),
                    SUM(total_invoices),
                    SUM(total_sales_amount)
                FROM dw.fact_daily_sales;
                """
            )
            fds_cnt, fds_zeros, fds_inv, fds_sum = cur.fetchone()
            assert fds_cnt == 6_376
            assert fds_zeros == 5
            assert fds_inv == 99_457
            assert fds_sum == Decimal("68551365.91")

            # 3. FACT_MARKETING_ENGAGEMENT & 4 label quality_flag saling eksklusif
            cur.execute(
                """
                SELECT quality_flag, COUNT(*)
                FROM dw.fact_marketing_engagement
                GROUP BY quality_flag;
                """
            )
            flag_counts = dict(cur.fetchall())
            assert sum(flag_counts.values()) == 10_000
            assert flag_counts == {
                "VALID": 7_157,
                "CONVERSION_WITHOUT_CLICKS": 1_638,
                "CLICKS_GT_VIEWS": 807,
                "ZERO_VIEWS_WITH_CLICKS": 398,
            }

            # 4. DIM_DATE kontinuitas 797 hari tanpa gap
            cur.execute(
                """
                SELECT COUNT(*), MIN(full_date), MAX(full_date), COUNT(*) FILTER (WHERE holiday_name IS NOT NULL)
                FROM dw.dim_date;
                """
            )
            dd_cnt, dd_min, dd_max, dd_hols = cur.fetchone()
            assert dd_cnt == 797
            assert dd_min == date(2021, 1, 1)
            assert dd_max == date(2023, 3, 8)
            assert (dd_max - dd_min).days + 1 == 797
            assert dd_hols > 0

            # 5. Semua 12 baris DIM_ENGAGEMENT_LEVEL terisi di fakta iklan
            cur.execute(
                "SELECT COUNT(DISTINCT engagement_level_key) FROM dw.fact_marketing_engagement;"
            )
            assert cur.fetchone()[0] == 12
    finally:
        conn.close()


def test_mart_views_reconcile_via_bi_viewer() -> None:
    """Dashboard role (role_bi_viewer) memperoleh angka identik 100% dari ketiga view mart."""
    conn = get_connection("role_bi_viewer")
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), SUM(sales_amount) FROM mart.v_sales_performance;")
            assert cur.fetchone() == (99_457, Decimal("68551365.91"))

            cur.execute(
                "SELECT COUNT(*), SUM(total_invoices), SUM(total_sales_amount) FROM mart.v_holiday_sales;"
            )
            assert cur.fetchone() == (6_376, 99_457, Decimal("68551365.91"))

            cur.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(total_invoices),
                    SUM(total_sales_amount),
                    SUM(ads_user_count),
                    SUM(valid_ads_user_count),
                    SUM(anomaly_ads_user_count)
                FROM mart.v_cross_channel_segment;
                """
            )
            assert cur.fetchone() == (
                16,
                Decimal("99457"),
                Decimal("68551365.91"),
                Decimal("10000"),
                Decimal("7157"),
                Decimal("2843"),
            )

            cur.execute(
                """
                SELECT
                    COUNT(DISTINCT engagement_level_key),
                    COUNT(DISTINCT quality_flag),
                    SUM(ads_user_count)
                FROM mart.v_marketing_engagement_summary;
                """
            )
            assert cur.fetchone() == (12, 4, Decimal("10000"))
    finally:
        conn.close()


def test_audit_run_log_recorded_success() -> None:
    """Memastikan eksekusi pipeline terbaru (standalone_etl atau Airflow dw_initial_load) tercatat SUCCESS."""
    conn = get_connection("role_etl_pipeline")
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT run_id, dag_id
                FROM audit.etl_run_log
                GROUP BY run_id, dag_id
                ORDER BY MAX(started_at) DESC
                LIMIT 1;
                """
            )
            row = cur.fetchone()
            assert row is not None
            latest_run_id, latest_dag_id = row

            cur.execute(
                """
                SELECT task_name, status
                FROM audit.etl_run_log
                WHERE run_id = %s
                ORDER BY log_id;
                """,
                (latest_run_id,),
            )
            tasks = cur.fetchall()
            assert all(status == "SUCCESS" for _, status in tasks), f"Ada task gagal: {tasks}"

            task_names = {t for t, _ in tasks}
            if latest_dag_id == "dw_initial_load":
                assert task_names == {
                    "extract_sales_excel",
                    "extract_customer_excel",
                    "extract_ads_csv",
                    "extract_public_holidays",
                    "transform_and_validate",
                    "load_dimensions",
                    "load_facts",
                    "reconcile_dw",
                    "verify_marts",
                }
            else:
                assert [t for t, _ in tasks] == [
                    "extract_all",
                    "transform_and_validate",
                    "load_dimensions",
                    "load_facts",
                    "reconcile_dw",
                    "verify_marts",
                ]
    finally:
        conn.close()
