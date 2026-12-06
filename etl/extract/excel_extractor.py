"""Ekstraktor berkas Excel internal (sales_data.xlsx & customer_data.xlsx) ke schema raw."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import psycopg2

from etl.utils.db import PROJECT_ROOT, bulk_insert
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.extract.excel")

DEFAULT_SALES_XLSX = PROJECT_ROOT / "data" / "raw" / "internal" / "sales_data.xlsx"
DEFAULT_CUSTOMER_XLSX = PROJECT_ROOT / "data" / "raw" / "internal" / "customer_data.xlsx"


def _cell_to_str_or_none(val: Any) -> str | None:
    if val is None or pd.isna(val):
        return None
    return str(val)


def extract_sales_excel(
    conn: psycopg2.extensions.connection,
    xlsx_path: Path = DEFAULT_SALES_XLSX,
) -> tuple[int, int]:
    """Membaca sheet sales_data dan memuat ke raw.stg_sales_raw (rename 'invoice date' -> invoice_date)."""
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Berkas sumber penjualan tidak ditemukan: {xlsx_path}")

    df = pd.read_excel(xlsx_path, sheet_name="sales_data", dtype=str)
    expected_cols = [
        "invoice_no",
        "customer_id",
        "category",
        "quantity",
        "invoice date",
        "price",
        "shopping_mall",
    ]
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib hilang pada {xlsx_path.name}: {missing}")

    source_label = xlsx_path.relative_to(PROJECT_ROOT).as_posix()
    rows = [
        (
            _cell_to_str_or_none(row["invoice_no"]),
            _cell_to_str_or_none(row["customer_id"]),
            _cell_to_str_or_none(row["category"]),
            _cell_to_str_or_none(row["quantity"]),
            _cell_to_str_or_none(row["invoice date"]),
            _cell_to_str_or_none(row["price"]),
            _cell_to_str_or_none(row["shopping_mall"]),
            source_label,
        )
        for _, row in df.iterrows()
    ]

    target_cols = [
        "invoice_no",
        "customer_id",
        "category",
        "quantity",
        "invoice_date",
        "price",
        "shopping_mall",
        "_source_file",
    ]

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE raw.stg_sales_raw;")
        loaded = bulk_insert(cur, "raw", "stg_sales_raw", target_cols, rows)

    logger.info("Extracted %d rows from %s -> raw.stg_sales_raw", loaded, source_label)
    return len(rows), loaded


def extract_customer_excel(
    conn: psycopg2.extensions.connection,
    xlsx_path: Path = DEFAULT_CUSTOMER_XLSX,
) -> tuple[int, int]:
    """Membaca sheet customer_data dan memuat ke raw.stg_customer_raw."""
    if not xlsx_path.exists():
        raise FileNotFoundError(f"Berkas sumber pelanggan tidak ditemukan: {xlsx_path}")

    df = pd.read_excel(xlsx_path, sheet_name="customer_data", dtype=str)
    expected_cols = ["customer_id", "gender", "age", "payment_method"]
    missing = [c for c in expected_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Kolom wajib hilang pada {xlsx_path.name}: {missing}")

    source_label = xlsx_path.relative_to(PROJECT_ROOT).as_posix()
    rows = [
        (
            _cell_to_str_or_none(row["customer_id"]),
            _cell_to_str_or_none(row["gender"]),
            _cell_to_str_or_none(row["age"]),
            _cell_to_str_or_none(row["payment_method"]),
            source_label,
        )
        for _, row in df.iterrows()
    ]

    target_cols = ["customer_id", "gender", "age", "payment_method", "_source_file"]

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE raw.stg_customer_raw;")
        loaded = bulk_insert(cur, "raw", "stg_customer_raw", target_cols, rows)

    logger.info("Extracted %d rows from %s -> raw.stg_customer_raw", loaded, source_label)
    return len(rows), loaded
