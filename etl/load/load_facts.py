"""Loader untuk 3 tabel fakta pada schema dw (FACT_SALES, FACT_DAILY_SALES, FACT_MARKETING_ENGAGEMENT)."""

from __future__ import annotations

import psycopg2

from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.load.facts")


def load_fact_sales(cur: psycopg2.extensions.cursor) -> int:
    """Memuat dw.fact_sales (99.457 faktur) dari clean.clean_sales."""
    cur.execute(
        """
        INSERT INTO dw.fact_sales (
            date_key,
            demography_key,
            product_category_key,
            payment_method_key,
            day_type_key,
            invoice_no,
            customer_id,
            quantity,
            sales_amount,
            unit_price
        )
        SELECT
            dd.date_key,
            dm.demography_key,
            pc.product_category_key,
            pm.payment_method_key,
            dt.day_type_key,
            cs.invoice_no,
            cs.customer_id,
            cs.quantity,
            cs.sales_amount,
            cs.unit_price
        FROM clean.clean_sales AS cs
        INNER JOIN dw.dim_date AS dd
            ON cs.invoice_date = dd.full_date
        INNER JOIN dw.dim_demography AS dm
            ON cs.gender = dm.gender
           AND cs.age_group = dm.age_group
        INNER JOIN dw.dim_product_category AS pc
            ON cs.category_name = pc.category_name
        INNER JOIN dw.dim_payment_method AS pm
            ON cs.payment_method_name = pm.payment_method_name
        INNER JOIN dw.dim_day_type AS dt
            ON cs.holiday_status = dt.holiday_status
           AND cs.day_category = dt.day_category
        ORDER BY cs.invoice_no;
        """
    )
    return cur.rowcount


def load_fact_daily_sales(cur: psycopg2.extensions.cursor) -> int:
    """Memuat dw.fact_daily_sales secara dense / zero-filled (797 tanggal x 8 kategori = 6.376 baris)."""
    cur.execute(
        """
        WITH ranked_holidays AS (
            SELECT
                ch.holiday_date,
                ch.holiday_status,
                ROW_NUMBER() OVER (
                    PARTITION BY ch.holiday_date
                    ORDER BY
                        CASE ch.holiday_status
                            WHEN 'National Holiday'   THEN 3
                            WHEN 'California Holiday' THEN 2
                            WHEN 'Observance'         THEN 1
                            ELSE 0
                        END DESC,
                        ch.holiday_name ASC
                ) AS rn
            FROM clean.clean_holidays AS ch
        ),
        date_with_day_type AS (
            SELECT
                dd.date_key,
                dt.day_type_key
            FROM dw.dim_date AS dd
            LEFT JOIN ranked_holidays AS rh
                ON dd.full_date = rh.holiday_date
               AND rh.rn = 1
            INNER JOIN dw.dim_day_type AS dt
                ON COALESCE(rh.holiday_status, 'Non-Holiday') = dt.holiday_status
               AND (CASE WHEN dd.is_weekend THEN 'Weekend' ELSE 'Weekday' END) = dt.day_category
        ),
        daily_agg AS (
            SELECT
                fs.date_key,
                fs.product_category_key,
                COUNT(*)::INT          AS total_invoices,
                SUM(fs.quantity)::INT  AS total_quantity,
                SUM(fs.sales_amount)   AS total_sales_amount
            FROM dw.fact_sales AS fs
            GROUP BY fs.date_key, fs.product_category_key
        )
        INSERT INTO dw.fact_daily_sales (
            date_key,
            product_category_key,
            day_type_key,
            total_invoices,
            total_quantity,
            total_sales_amount
        )
        SELECT
            ddt.date_key,
            pc.product_category_key,
            ddt.day_type_key,
            COALESCE(da.total_invoices, 0)        AS total_invoices,
            COALESCE(da.total_quantity, 0)        AS total_quantity,
            COALESCE(da.total_sales_amount, 0.00) AS total_sales_amount
        FROM date_with_day_type AS ddt
        CROSS JOIN dw.dim_product_category AS pc
        LEFT JOIN daily_agg AS da
            ON ddt.date_key = da.date_key
           AND pc.product_category_key = da.product_category_key
        ORDER BY ddt.date_key, pc.product_category_key;
        """
    )
    return cur.rowcount


def load_fact_marketing_engagement(cur: psycopg2.extensions.cursor) -> int:
    """Memuat dw.fact_marketing_engagement (10.000 pengguna iklan, tanpa date_key, anomali tetap dimuat)."""
    cur.execute(
        """
        INSERT INTO dw.fact_marketing_engagement (
            demography_key,
            engagement_level_key,
            user_id,
            ad_views_per_day,
            ad_clicks_per_day,
            purchase_conversion_rate,
            quality_flag
        )
        SELECT
            dm.demography_key,
            el.engagement_level_key,
            ca.user_id,
            ca.ad_views_per_day,
            ca.ad_clicks_per_day,
            ca.purchase_conversion_rate,
            ca.quality_flag
        FROM clean.clean_ads AS ca
        INNER JOIN dw.dim_demography AS dm
            ON ca.gender = dm.gender
           AND ca.age_group = dm.age_group
        INNER JOIN dw.dim_engagement_level AS el
            ON ca.view_band = el.view_band
           AND ca.click_band = el.click_band
        ORDER BY ca.user_id;
        """
    )
    return cur.rowcount


def load_all_facts(conn: psycopg2.extensions.connection) -> tuple[int, int]:
    """Me-reload ketiga tabel fakta secara atomik (TRUNCATE hanya pada tabel fakta)."""
    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM clean.clean_sales;")
        n_clean_sales = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM clean.clean_ads;")
        n_clean_ads = cur.fetchone()[0]

        cur.execute(
            "TRUNCATE TABLE dw.fact_sales, dw.fact_daily_sales, dw.fact_marketing_engagement;"
        )
        loaded_sales = load_fact_sales(cur)
        loaded_daily = load_fact_daily_sales(cur)
        loaded_ads = load_fact_marketing_engagement(cur)

    total_read = n_clean_sales + n_clean_ads
    total_loaded = loaded_sales + loaded_daily + loaded_ads
    logger.info(
        "Load fakta selesai: fact_sales=%d, fact_daily_sales=%d, fact_marketing_engagement=%d",
        loaded_sales,
        loaded_daily,
        loaded_ads,
    )
    return total_read, total_loaded
