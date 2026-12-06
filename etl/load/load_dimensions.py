"""Loader idempotent (INSERT ... ON CONFLICT DO UPDATE) untuk 6 tabel dimensi pada schema dw."""

from __future__ import annotations

from datetime import date, timedelta

import psycopg2
from psycopg2 import extras

from etl.transform.enricher import build_holiday_lookup
from etl.transform.formatter import build_dim_date_row
from etl.transform.validator import (
    MAX_INVOICE_DATE,
    MIN_INVOICE_DATE,
    REFERENCE_CATEGORY_PRICES,
    VALID_PAYMENT_METHODS,
)
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.load.dimensions")


def load_dim_date(
    cur: psycopg2.extensions.cursor,
    start_date: date = MIN_INVOICE_DATE,
    end_date: date = MAX_INVOICE_DATE,
) -> int:
    """Memuat 797 hari kontinu (2021-01-01 s.d. 2023-03-08) ke dw.dim_date secara idempotent."""
    cur.execute(
        """
        SELECT holiday_date, holiday_name, holiday_status
        FROM clean.clean_holidays
        ORDER BY holiday_date, holiday_name;
        """
    )
    holiday_lookup = build_holiday_lookup(cur.fetchall())

    total_days = (end_date - start_date).days + 1
    rows = []
    for offset in range(total_days):
        dt = start_date + timedelta(days=offset)
        h_info = holiday_lookup.get(dt)
        holiday_name = h_info[0] if h_info else None
        rows.append(build_dim_date_row(dt, holiday_name))

    upsert_sql = """
        INSERT INTO dw.dim_date (
            date_key,
            full_date,
            year,
            quarter,
            month,
            month_name,
            day,
            day_of_week,
            day_name,
            is_weekend,
            holiday_name
        )
        VALUES %s
        ON CONFLICT (date_key) DO UPDATE SET
            full_date    = EXCLUDED.full_date,
            year         = EXCLUDED.year,
            quarter      = EXCLUDED.quarter,
            month        = EXCLUDED.month,
            month_name   = EXCLUDED.month_name,
            day          = EXCLUDED.day,
            day_of_week  = EXCLUDED.day_of_week,
            day_name     = EXCLUDED.day_name,
            is_weekend   = EXCLUDED.is_weekend,
            holiday_name = EXCLUDED.holiday_name;
    """
    extras.execute_values(cur, upsert_sql, rows, page_size=1000)
    return len(rows)


def load_dim_product_category(cur: psycopg2.extensions.cursor) -> int:
    """Memuat 8 kategori produk dan harga satuan referensinya secara idempotent."""
    rows = sorted(REFERENCE_CATEGORY_PRICES.items(), key=lambda kv: kv[0])
    upsert_sql = """
        INSERT INTO dw.dim_product_category (category_name, reference_unit_price)
        VALUES %s
        ON CONFLICT (category_name) DO UPDATE SET
            reference_unit_price = EXCLUDED.reference_unit_price;
    """
    extras.execute_values(cur, upsert_sql, rows)
    return len(rows)


def load_dim_payment_method(cur: psycopg2.extensions.cursor) -> int:
    """Memuat 3 metode pembayaran secara idempotent."""
    rows = [(pm,) for pm in sorted(VALID_PAYMENT_METHODS)]
    upsert_sql = """
        INSERT INTO dw.dim_payment_method (payment_method_name)
        VALUES %s
        ON CONFLICT (payment_method_name) DO UPDATE SET
            payment_method_name = EXCLUDED.payment_method_name;
    """
    extras.execute_values(cur, upsert_sql, rows)
    return len(rows)


def verify_seeded_dimensions(cur: psycopg2.extensions.cursor) -> tuple[int, int, int]:
    """Memastikan dimensi konseptual yang di-seed (demography, engagement_level, day_type) sesuai target."""
    cur.execute("SELECT COUNT(*) FROM dw.dim_demography;")
    n_demo = cur.fetchone()[0]
    if n_demo != 16:
        raise RuntimeError(f"dw.dim_demography harus berisi tepat 16 baris, aktual: {n_demo}")

    cur.execute("SELECT COUNT(*) FROM dw.dim_engagement_level;")
    n_eng = cur.fetchone()[0]
    if n_eng != 12:
        raise RuntimeError(f"dw.dim_engagement_level harus berisi tepat 12 baris, aktual: {n_eng}")

    cur.execute("SELECT COUNT(*) FROM dw.dim_day_type;")
    n_day = cur.fetchone()[0]
    if not (1 <= n_day <= 10):
        raise RuntimeError(f"dw.dim_day_type harus berisi 1..10 baris, aktual: {n_day}")

    return n_demo, n_eng, n_day


def load_all_dimensions(conn: psycopg2.extensions.connection) -> tuple[int, int]:
    """Memuat/memperbarui seluruh dimensi tanpa TRUNCATE pada tabel dimensi."""
    with conn.cursor() as cur:
        n_date = load_dim_date(cur)
        n_cat = load_dim_product_category(cur)
        n_pay = load_dim_payment_method(cur)
        n_demo, n_eng, n_day = verify_seeded_dimensions(cur)

    total_upserted = n_date + n_cat + n_pay
    logger.info(
        "Load dimensi selesai: dim_date=%d, dim_product_category=%d, dim_payment_method=%d "
        "(seed verified: dim_demography=%d, dim_engagement_level=%d, dim_day_type=%d)",
        n_date,
        n_cat,
        n_pay,
        n_demo,
        n_eng,
        n_day,
    )
    return total_upserted, total_upserted
