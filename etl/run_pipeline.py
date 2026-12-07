"""Orkestrator standalone pipeline ETL Pacifica Retail Data Warehouse (Tahap 3).

Urutan eksekusi:
1. extract_sales_excel, extract_customer_excel, extract_ads_csv, extract_public_holidays
2. transform_and_validate (25 aturan -> schema clean)
3. load_dimensions (idempotent ON CONFLICT DO UPDATE)
4. load_facts (TRUNCATE & INSERT ke 3 tabel fakta)
5. reconcile_dw (VL-09: pemeriksaan selisih 0.00 lintas raw -> clean -> dw)
6. verify_marts (verifikasi 3 SQL View pada schema mart melalui role_bi_viewer)
"""

from __future__ import annotations

import sys
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from etl.extract.csv_extractor import extract_ads_csv  # noqa: E402
from etl.extract.excel_extractor import extract_customer_excel, extract_sales_excel  # noqa: E402
from etl.extract.holiday_api_extractor import extract_public_holidays  # noqa: E402
from etl.load.load_dimensions import load_all_dimensions  # noqa: E402
from etl.load.load_facts import load_all_facts  # noqa: E402
from etl.transform.validator import run_transform_stage  # noqa: E402
from etl.utils.audit import audit_task  # noqa: E402
from etl.utils.db import get_connection, get_etl_connection  # noqa: E402
from etl.utils.logger import get_logger  # noqa: E402

logger = get_logger("pacifica_etl.runner")

EXPECTED_SALES_ROWS = 99_457
EXPECTED_SALES_TOTAL = Decimal("68551365.91")
EXPECTED_DAILY_ROWS = 6_376
EXPECTED_ZERO_DAILY_ROWS = 5
EXPECTED_ADS_ROWS = 10_000


def reconcile_dw(conn) -> dict[str, Any]:
    """Aturan VL-09: Rekonsiliasi ketat jumlah baris dan total sales_amount antara raw, clean, dan dw."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                COUNT(*)::INT,
                COALESCE(SUM(TRIM(price)::NUMERIC(14, 2)), 0.00)
            FROM raw.stg_sales_raw;
            """
        )
        raw_sales_cnt, raw_sales_sum = cur.fetchone()

        cur.execute(
            """
            SELECT COUNT(*)::INT, COALESCE(SUM(sales_amount), 0.00)
            FROM clean.clean_sales;
            """
        )
        clean_sales_cnt, clean_sales_sum = cur.fetchone()

        cur.execute(
            """
            SELECT COUNT(*)::INT, COALESCE(SUM(sales_amount), 0.00)
            FROM dw.fact_sales;
            """
        )
        fact_sales_cnt, fact_sales_sum = cur.fetchone()

        cur.execute(
            """
            SELECT
                COUNT(*)::INT,
                COUNT(*) FILTER (WHERE total_invoices = 0 AND total_sales_amount = 0)::INT,
                COALESCE(SUM(total_invoices), 0)::INT,
                COALESCE(SUM(total_sales_amount), 0.00)
            FROM dw.fact_daily_sales;
            """
        )
        daily_cnt, daily_zero_cnt, daily_inv_sum, daily_sales_sum = cur.fetchone()

        cur.execute("SELECT COUNT(*)::INT FROM raw.stg_ads_raw;")
        raw_ads_cnt = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*)::INT FROM clean.clean_ads;")
        clean_ads_cnt = cur.fetchone()[0]
        cur.execute(
            """
            SELECT
                COUNT(*)::INT,
                COUNT(*) FILTER (WHERE quality_flag <> 'VALID')::INT
            FROM dw.fact_marketing_engagement;
            """
        )
        fact_ads_cnt, fact_ads_anomalies = cur.fetchone()

        cur.execute("SELECT COUNT(*)::INT FROM clean.rejected_records;")
        rejected_cnt = cur.fetchone()[0]

        dim_counts: dict[str, int] = {}
        for dim_tbl in (
            "dim_date",
            "dim_demography",
            "dim_product_category",
            "dim_payment_method",
            "dim_engagement_level",
            "dim_day_type",
        ):
            cur.execute(f"SELECT COUNT(*)::INT FROM dw.{dim_tbl};")
            dim_counts[dim_tbl] = cur.fetchone()[0]

    checks: list[tuple[str, bool, str]] = [
        (
            "fact_sales_count",
            raw_sales_cnt == clean_sales_cnt == fact_sales_cnt == EXPECTED_SALES_ROWS,
            f"raw={raw_sales_cnt}, clean={clean_sales_cnt}, dw={fact_sales_cnt}, target={EXPECTED_SALES_ROWS}",
        ),
        (
            "fact_sales_amount",
            raw_sales_sum == clean_sales_sum == fact_sales_sum == EXPECTED_SALES_TOTAL,
            f"raw={raw_sales_sum}, clean={clean_sales_sum}, dw={fact_sales_sum}, target={EXPECTED_SALES_TOTAL}",
        ),
        (
            "fact_daily_sales_dense",
            daily_cnt == EXPECTED_DAILY_ROWS
            and daily_zero_cnt == EXPECTED_ZERO_DAILY_ROWS
            and daily_inv_sum == EXPECTED_SALES_ROWS
            and daily_sales_sum == EXPECTED_SALES_TOTAL,
            f"rows={daily_cnt} (zeros={daily_zero_cnt}), sum_inv={daily_inv_sum}, sum_sales={daily_sales_sum}",
        ),
        (
            "fact_marketing_engagement",
            raw_ads_cnt == clean_ads_cnt == fact_ads_cnt == EXPECTED_ADS_ROWS and fact_ads_anomalies > 0,
            f"raw={raw_ads_cnt}, clean={clean_ads_cnt}, dw={fact_ads_cnt}, anomalies={fact_ads_anomalies}",
        ),
        (
            "rejected_records_zero",
            rejected_cnt == 0,
            f"rejected_records={rejected_cnt}",
        ),
        (
            "dimension_counts",
            dim_counts["dim_date"] == 797
            and dim_counts["dim_demography"] == 16
            and dim_counts["dim_product_category"] == 8
            and dim_counts["dim_payment_method"] == 3
            and dim_counts["dim_engagement_level"] == 12
            and 1 <= dim_counts["dim_day_type"] <= 10,
            f"dims={dim_counts}",
        ),
    ]

    failures = [f"{name}: {detail}" for name, passed, detail in checks if not passed]
    if failures:
        raise RuntimeError("[VL-09] Rekonsiliasi DW GAGAL -> " + " | ".join(failures))

    summary = {
        "fact_sales_rows": fact_sales_cnt,
        "fact_sales_amount": str(fact_sales_sum),
        "fact_daily_sales_rows": daily_cnt,
        "fact_daily_sales_zero_rows": daily_zero_cnt,
        "fact_marketing_rows": fact_ads_cnt,
        "fact_marketing_anomalies": fact_ads_anomalies,
        "rejected_records": rejected_cnt,
        "dimensions": dim_counts,
    }
    logger.info("[VL-09] Rekonsiliasi DW PASS: %s", summary)
    return summary


def verify_marts() -> dict[str, Any]:
    """Memverifikasi ketiga view schema mart menggunakan koneksi role_bi_viewer."""
    viewer_conn = get_connection("role_bi_viewer")
    try:
        with viewer_conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*)::INT, COALESCE(SUM(sales_amount), 0.00) FROM mart.v_sales_performance;"
            )
            v_sales_cnt, v_sales_sum = cur.fetchone()

            cur.execute(
                "SELECT COUNT(*)::INT, COALESCE(SUM(total_sales_amount), 0.00) FROM mart.v_holiday_sales;"
            )
            v_hol_cnt, v_hol_sum = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COUNT(*)::INT,
                    COALESCE(SUM(total_sales_amount), 0.00),
                    COALESCE(SUM(ads_user_count), 0)::INT
                FROM mart.v_cross_channel_segment;
                """
            )
            v_seg_cnt, v_seg_sales_sum, v_seg_ads_cnt = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COUNT(DISTINCT engagement_level_key)::INT,
                    COALESCE(SUM(ads_user_count), 0)::INT
                FROM mart.v_marketing_engagement_summary;
                """
            )
            v_eng_bands, v_eng_ads_cnt = cur.fetchone()
    finally:
        viewer_conn.close()

    if not (
        v_sales_cnt == EXPECTED_SALES_ROWS
        and v_sales_sum == EXPECTED_SALES_TOTAL
        and v_hol_cnt == EXPECTED_DAILY_ROWS
        and v_hol_sum == EXPECTED_SALES_TOTAL
        and v_seg_cnt == 16
        and v_seg_sales_sum == EXPECTED_SALES_TOTAL
        and v_seg_ads_cnt == EXPECTED_ADS_ROWS
        and v_eng_bands == 12
        and v_eng_ads_cnt == EXPECTED_ADS_ROWS
    ):
        raise RuntimeError(
            f"Verifikasi Data Mart GAGAL: v_sales=({v_sales_cnt}, {v_sales_sum}), "
            f"v_holiday=({v_hol_cnt}, {v_hol_sum}), "
            f"v_cross_channel=({v_seg_cnt}, {v_seg_sales_sum}, {v_seg_ads_cnt}), "
            f"v_marketing_engagement=({v_eng_bands}, {v_eng_ads_cnt})"
        )

    mart_summary = {
        "v_sales_performance": (v_sales_cnt, str(v_sales_sum)),
        "v_holiday_sales": (v_hol_cnt, str(v_hol_sum)),
        "v_cross_channel_segment": (v_seg_cnt, str(v_seg_sales_sum), v_seg_ads_cnt),
        "v_marketing_engagement_summary": (v_eng_bands, v_eng_ads_cnt),
    }
    logger.info("Verifikasi Data Mart (role_bi_viewer) PASS: %s", mart_summary)
    return mart_summary


def run_pipeline(dag_id: str = "standalone_etl") -> dict[str, Any]:
    """Menjalankan keseluruhan tahapan ETL secara end-to-end dan idempotent."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{ts}_{uuid.uuid4().hex[:8]}"
    logger.info("=== MEMULAI PIPELINE ETL PACIFICA DW (run_id=%s) ===", run_id)

    conn = get_etl_connection()
    try:
        # 1. EXTRACT
        with audit_task(run_id, "extract_all", dag_id=dag_id) as m:
            with conn:
                r1, l1 = extract_sales_excel(conn)
                r2, l2 = extract_customer_excel(conn)
                r3, l3 = extract_ads_csv(conn)
                r4, l4 = extract_public_holidays(conn)
            m.rows_read = r1 + r2 + r3 + r4
            m.rows_loaded = l1 + l2 + l3 + l4

        # 2. TRANSFORM & VALIDATE
        with audit_task(run_id, "transform_and_validate", dag_id=dag_id) as m:
            with conn:
                t_read, t_loaded, t_rejected = run_transform_stage(conn, run_id=run_id)
            m.rows_read = t_read
            m.rows_loaded = t_loaded
            m.rows_rejected = t_rejected

        # 3. LOAD DIMENSIONS
        with audit_task(run_id, "load_dimensions", dag_id=dag_id) as m:
            with conn:
                d_read, d_loaded = load_all_dimensions(conn)
            m.rows_read = d_read
            m.rows_loaded = d_loaded

        # 4. LOAD FACTS
        with audit_task(run_id, "load_facts", dag_id=dag_id) as m:
            with conn:
                f_read, f_loaded = load_all_facts(conn)
            m.rows_read = f_read
            m.rows_loaded = f_loaded

        # 5. RECONCILE DW (VL-09)
        with audit_task(run_id, "reconcile_dw", dag_id=dag_id) as m:
            recon_summary = reconcile_dw(conn)
            m.rows_read = recon_summary["fact_sales_rows"] + recon_summary["fact_marketing_rows"]
            m.rows_loaded = m.rows_read

        # 6. VERIFY MARTS (via role_bi_viewer)
        with audit_task(run_id, "verify_marts", dag_id=dag_id) as m:
            mart_summary = verify_marts()
            m.rows_read = EXPECTED_SALES_ROWS + EXPECTED_DAILY_ROWS + 16
            m.rows_loaded = m.rows_read

        logger.info("=== PIPELINE ETL SELESAI SUKSES (run_id=%s) ===", run_id)
        return {"run_id": run_id, "reconciliation": recon_summary, "marts": mart_summary}
    finally:
        conn.close()


if __name__ == "__main__":
    run_pipeline()
