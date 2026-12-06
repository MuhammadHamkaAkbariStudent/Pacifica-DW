"""Ekstraktor berkas CSV iklan digital sintetis ke raw.stg_ads_raw."""

from __future__ import annotations

import csv
from pathlib import Path

import psycopg2

from etl.utils.db import PROJECT_ROOT, bulk_insert
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.extract.csv")

DEFAULT_ADS_CSV = PROJECT_ROOT / "data" / "raw" / "external" / "ecommerce_digital_ads_clean.csv"

ADS_RAW_COLUMNS = [
    "user_id",
    "age",
    "gender",
    "income_level",
    "product_category_preference",
    "preferred_payment_method",
    "monthly_spend",
    "average_order_value",
    "weekend_shopper",
    "ad_views_per_day",
    "ad_clicks_per_day",
    "purchase_conversion_rate",
    "last_purchase_date",
]


def extract_ads_csv(
    conn: psycopg2.extensions.connection,
    csv_path: Path = DEFAULT_ADS_CSV,
) -> tuple[int, int]:
    """Membaca seluruh 13 kolom ecommerce_digital_ads_clean.csv sebagai TEXT ke raw.stg_ads_raw."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Berkas sumber iklan tidak ditemukan: {csv_path}")

    source_label = csv_path.relative_to(PROJECT_ROOT).as_posix()
    rows: list[tuple[str | None, ...]] = []

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"Header CSV kosong pada {csv_path}")
        missing = [c for c in ADS_RAW_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"Kolom wajib hilang pada {csv_path.name}: {missing}")

        for rec in reader:
            row_vals = tuple(
                (rec[col] if rec[col] != "" else None) for col in ADS_RAW_COLUMNS
            ) + (source_label,)
            rows.append(row_vals)

    target_cols = ADS_RAW_COLUMNS + ["_source_file"]
    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE raw.stg_ads_raw;")
        loaded = bulk_insert(cur, "raw", "stg_ads_raw", target_cols, rows)

    logger.info("Extracted %d rows from %s -> raw.stg_ads_raw", loaded, source_label)
    return len(rows), loaded
