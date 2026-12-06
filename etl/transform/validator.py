"""Aturan Validation (VL-01 s.d. VL-08) serta orkestrasi Transform raw -> clean."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Mapping, Sequence

import psycopg2

from etl.transform.cleaner import (
    clean_text,
    normalize_category,
    normalize_gender,
    normalize_payment_method,
    parse_mixed_invoice_date,
    parse_optional_age,
    parse_strict_decimal,
    parse_strict_int,
    standardize_shopping_mall,
)
from etl.transform.enricher import (
    HOLIDAY_STATUS_PRIORITY,
    build_holiday_lookup,
    classify_holiday_status,
    derive_ads_quality_flag,
    derive_age_group,
    derive_day_category,
    derive_engagement_bands,
)
from etl.transform.formatter import compute_sales_amounts, format_conversion_rate
from etl.utils.db import bulk_insert
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.transform.validator")

# Referensi harga satuan konstan 8 kategori (VL-03 & VL-06)
REFERENCE_CATEGORY_PRICES: dict[str, Decimal] = {
    "Clothing": Decimal("300.08"),
    "Cosmetics": Decimal("40.66"),
    "Food & Beverage": Decimal("5.23"),
    "Toys": Decimal("35.84"),
    "Shoes": Decimal("600.17"),
    "Souvenir": Decimal("11.73"),
    "Technology": Decimal("1050.00"),
    "Books": Decimal("15.15"),
}

VALID_GENDERS = {"Female", "Male"}
VALID_PAYMENT_METHODS = {"Cash", "Credit Card", "Debit Card"}

MIN_INVOICE_DATE = date(2021, 1, 1)
MAX_INVOICE_DATE = date(2023, 3, 8)

RULE_CODE_RE = re.compile(r"^\[([A-Z]{2}-\d{2})\]\s*(.*)$")


@dataclass
class RejectedRecord:
    """Representasi baris gagal validasi untuk dimuat ke clean.rejected_records."""

    source_table: str
    record_identifier: str | None
    rule_code: str
    rejection_reason: str
    raw_record: dict[str, Any]


def _extract_rule_and_reason(exc: Exception, default_rule: str) -> tuple[str, str]:
    msg = str(exc)
    match = RULE_CODE_RE.match(msg)
    if match:
        return match.group(1), match.group(2)
    return default_rule, msg


def transform_holiday_records(
    raw_rows: Sequence[Mapping[str, Any]],
) -> tuple[list[tuple[Any, ...]], list[RejectedRecord]]:
    """Membersihkan, memfilter (US nasional & US-CA), dan memvalidasi hari libur ke clean_holidays."""
    rejected: list[RejectedRecord] = []
    # Deduplikasi (holiday_date, holiday_name) dengan mengambil status berprioritas tertinggi (CL-02)
    dedup_map: dict[tuple[date, str], tuple[Any, ...]] = {}

    for rec in raw_rows:
        raw_date = clean_text(rec.get("date"))
        h_name = clean_text(rec.get("holiday_name"))
        local_name = clean_text(rec.get("local_name"))

        if raw_date is None or h_name is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_public_holidays",
                    record_identifier=raw_date or h_name,
                    rule_code="CL-01",
                    rejection_reason="Tanggal atau nama hari libur kosong.",
                    raw_record=dict(rec),
                )
            )
            continue

        try:
            h_date = date.fromisoformat(raw_date)
        except ValueError as exc:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_public_holidays",
                    record_identifier=raw_date,
                    rule_code="VL-08",
                    rejection_reason=f"Tanggal hari libur tidak valid: {exc}",
                    raw_record=dict(rec),
                )
            )
            continue

        is_global = str(rec.get("is_global", "")).strip().lower() == "true"
        counties_raw = rec.get("counties")
        types_raw = rec.get("types")
        counties = json.loads(counties_raw) if counties_raw else None
        types = json.loads(types_raw) if types_raw else None

        status = classify_holiday_status(is_global=is_global, counties=counties, types=types)
        if status is None:
            # Hari libur negara bagian lain di luar California -> diabaikan (bukan error)
            continue

        key = (h_date, h_name)
        candidate = (
            h_date,
            h_name,
            local_name,
            status,
            is_global,
            counties_raw,
            types_raw,
        )
        existing = dedup_map.get(key)
        if existing is None or HOLIDAY_STATUS_PRIORITY[status] > HOLIDAY_STATUS_PRIORITY[existing[3]]:
            dedup_map[key] = candidate

    clean_rows = sorted(dedup_map.values(), key=lambda r: (r[0], r[1]))
    return clean_rows, rejected


def transform_sales_and_customers(
    sales_rows: Sequence[Mapping[str, Any]],
    customer_rows: Sequence[Mapping[str, Any]],
    holiday_lookup: Mapping[date, tuple[str, str]],
) -> tuple[list[tuple[Any, ...]], list[RejectedRecord]]:
    """Menjalankan aturan CL, VL, EN, dan FM untuk menggabungkan 1:1 sales + customer ke clean_sales."""
    rejected: list[RejectedRecord] = []

    # 1. Validasi dan indeks data pelanggan berdasarkan customer_id (CL-01, CL-02, VL-04, VL-06)
    customers_by_id: dict[str, dict[str, Any]] = {}
    matched_customer_ids: set[str] = set()

    for crec in customer_rows:
        cid = clean_text(crec.get("customer_id"))
        if cid is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=None,
                    rule_code="CL-01",
                    rejection_reason="customer_id kosong pada stg_customer_raw.",
                    raw_record=dict(crec),
                )
            )
            continue

        if cid in customers_by_id:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code="CL-02",
                    rejection_reason=f"Duplikat customer_id '{cid}' pada stg_customer_raw.",
                    raw_record=dict(crec),
                )
            )
            continue

        gender = normalize_gender(crec.get("gender"))
        payment_method = normalize_payment_method(crec.get("payment_method"))

        if gender is None or payment_method is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code="CL-01",
                    rejection_reason="gender atau payment_method kosong.",
                    raw_record=dict(crec),
                )
            )
            continue

        if gender not in VALID_GENDERS:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code="VL-06",
                    rejection_reason=f"Domain gender tidak valid: {gender!r}",
                    raw_record=dict(crec),
                )
            )
            continue

        if payment_method not in VALID_PAYMENT_METHODS:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code="VL-06",
                    rejection_reason=f"Domain payment_method tidak valid: {payment_method!r}",
                    raw_record=dict(crec),
                )
            )
            continue

        try:
            age = parse_optional_age(crec.get("age"))
            if age is not None and not (18 <= age <= 120):
                raise ValueError(f"[VL-06] Nilai age pelanggan di luar rentang 18-120: {age}")
            age_group = derive_age_group(age)
        except ValueError as exc:
            code, reason = _extract_rule_and_reason(exc, "CL-06")
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code=code,
                    rejection_reason=reason,
                    raw_record=dict(crec),
                )
            )
            continue

        customers_by_id[cid] = {
            "gender": gender,
            "age": age,
            "age_group": age_group,
            "payment_method_name": payment_method,
            "_raw": crec,
        }

    # 2. Validasi baris penjualan + join 1:1 ke pelanggan
    seen_invoices: set[str] = set()
    seen_sales_customers: set[str] = set()
    clean_sales_rows: list[tuple[Any, ...]] = []

    for srec in sales_rows:
        inv_no = clean_text(srec.get("invoice_no"))
        cid = clean_text(srec.get("customer_id"))
        category = normalize_category(srec.get("category"))
        mall = standardize_shopping_mall(srec.get("shopping_mall"))

        if inv_no is None or cid is None or category is None or mall is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no or cid,
                    rule_code="CL-01",
                    rejection_reason="Kolom teks wajib (invoice_no/customer_id/category/shopping_mall) kosong.",
                    raw_record=dict(srec),
                )
            )
            continue

        if inv_no in seen_invoices:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="CL-02",
                    rejection_reason=f"Duplikat invoice_no '{inv_no}'.",
                    raw_record=dict(srec),
                )
            )
            continue

        if cid in seen_sales_customers:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-01",
                    rejection_reason=f"customer_id '{cid}' muncul lebih dari sekali pada stg_sales_raw (bukan 1:1).",
                    raw_record=dict(srec),
                )
            )
            continue

        cust = customers_by_id.get(cid)
        if cust is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-01",
                    rejection_reason=f"customer_id '{cid}' tidak ditemukan/valid pada stg_customer_raw.",
                    raw_record=dict(srec),
                )
            )
            continue

        if category not in REFERENCE_CATEGORY_PRICES:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-06",
                    rejection_reason=f"Kategori produk tidak dikenal: {category!r}",
                    raw_record=dict(srec),
                )
            )
            continue

        try:
            inv_date = parse_mixed_invoice_date(srec.get("invoice_date"))
        except ValueError as exc:
            code, reason = _extract_rule_and_reason(exc, "CL-03")
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code=code,
                    rejection_reason=reason,
                    raw_record=dict(srec),
                )
            )
            continue

        if not (MIN_INVOICE_DATE <= inv_date <= MAX_INVOICE_DATE):
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-05",
                    rejection_reason=f"invoice_date {inv_date} di luar rentang {MIN_INVOICE_DATE}..{MAX_INVOICE_DATE}.",
                    raw_record=dict(srec),
                )
            )
            continue

        try:
            qty = parse_strict_int(srec.get("quantity"), "quantity")
            price = parse_strict_decimal(srec.get("price"), "price")
        except ValueError as exc:
            code, reason = _extract_rule_and_reason(exc, "CL-06")
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code=code,
                    rejection_reason=reason,
                    raw_record=dict(srec),
                )
            )
            continue

        if qty <= 0:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-02",
                    rejection_reason=f"quantity harus > 0, diterima: {qty}",
                    raw_record=dict(srec),
                )
            )
            continue

        if price <= Decimal("0"):
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-03",
                    rejection_reason=f"price harus > 0, diterima: {price}",
                    raw_record=dict(srec),
                )
            )
            continue

        sales_amount, unit_price = compute_sales_amounts(price=price, quantity=qty)
        expected_unit_price = REFERENCE_CATEGORY_PRICES[category]
        if unit_price != expected_unit_price:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_sales_raw",
                    record_identifier=inv_no,
                    rule_code="VL-03",
                    rejection_reason=(
                        f"unit_price {unit_price} tidak sesuai harga referensi kategori "
                        f"{category} ({expected_unit_price})."
                    ),
                    raw_record=dict(srec),
                )
            )
            continue

        seen_invoices.add(inv_no)
        seen_sales_customers.add(cid)
        matched_customer_ids.add(cid)

        h_info = holiday_lookup.get(inv_date)
        holiday_name = h_info[0] if h_info else None
        holiday_status = h_info[1] if h_info else "Non-Holiday"
        day_category = derive_day_category(inv_date)

        clean_sales_rows.append(
            (
                inv_no,
                cid,
                inv_date,
                category,
                qty,
                sales_amount,
                unit_price,
                cust["gender"],
                cust["age"],
                cust["age_group"],
                cust["payment_method_name"],
                mall,
                holiday_name,
                holiday_status,
                day_category,
            )
        )

    # Cek pelanggan tanpa pasangan penjualan (VL-01: pelanggaran relasi 1:1)
    for cid, cust in customers_by_id.items():
        if cid not in matched_customer_ids:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_customer_raw",
                    record_identifier=cid,
                    rule_code="VL-01",
                    rejection_reason=f"customer_id '{cid}' pada stg_customer_raw tidak memiliki transaksi di stg_sales_raw.",
                    raw_record=dict(cust["_raw"]),
                )
            )

    return clean_sales_rows, rejected


def transform_ads_records(
    ads_rows: Sequence[Mapping[str, Any]],
) -> tuple[list[tuple[Any, ...]], list[RejectedRecord]]:
    """Menjalankan aturan CL, VL-06, VL-07, EN-01, EN-05, dan FM-05 untuk data iklan sintetis."""
    rejected: list[RejectedRecord] = []
    seen_users: set[int] = set()
    clean_ads_rows: list[tuple[Any, ...]] = []

    for rec in ads_rows:
        raw_uid = clean_text(rec.get("user_id"))
        try:
            user_id = parse_strict_int(raw_uid, "user_id")
        except ValueError as exc:
            code, reason = _extract_rule_and_reason(exc, "CL-01")
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=raw_uid,
                    rule_code=code,
                    rejection_reason=reason,
                    raw_record=dict(rec),
                )
            )
            continue

        if user_id in seen_users:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code="CL-02",
                    rejection_reason=f"Duplikat user_id '{user_id}' pada stg_ads_raw.",
                    raw_record=dict(rec),
                )
            )
            continue

        gender = normalize_gender(rec.get("gender"))
        if gender is None:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code="CL-01",
                    rejection_reason="Kolom wajib 'gender' kosong pada stg_ads_raw.",
                    raw_record=dict(rec),
                )
            )
            continue

        if gender not in VALID_GENDERS:
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code="VL-06",
                    rejection_reason=f"Domain gender iklan tidak valid: {gender!r}",
                    raw_record=dict(rec),
                )
            )
            continue

        try:
            age = parse_strict_int(rec.get("age"), "age")
            views = parse_strict_int(rec.get("ad_views_per_day"), "ad_views_per_day")
            clicks = parse_strict_int(rec.get("ad_clicks_per_day"), "ad_clicks_per_day")
            conv_raw = parse_strict_decimal(rec.get("purchase_conversion_rate"), "purchase_conversion_rate")
        except ValueError as exc:
            code, reason = _extract_rule_and_reason(exc, "CL-06")
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code=code,
                    rejection_reason=reason,
                    raw_record=dict(rec),
                )
            )
            continue

        if not (18 <= age <= 120):
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code="VL-06",
                    rejection_reason=f"age iklan di luar rentang 18-120: {age}",
                    raw_record=dict(rec),
                )
            )
            continue

        if not (0 <= views <= 20) or not (0 <= clicks <= 5) or not (Decimal("0") <= conv_raw <= Decimal("100")):
            rejected.append(
                RejectedRecord(
                    source_table="raw.stg_ads_raw",
                    record_identifier=str(user_id),
                    rule_code="VL-07",
                    rejection_reason=(
                        f"Metrik iklan di luar rentang valid (views={views}, clicks={clicks}, conv={conv_raw})."
                    ),
                    raw_record=dict(rec),
                )
            )
            continue

        seen_users.add(user_id)
        age_group = derive_age_group(age)
        conv_rate = format_conversion_rate(conv_raw)
        view_band, click_band = derive_engagement_bands(views, clicks)
        # Anomali perilaku iklan TIDAK dibuang; ditandai di quality_flag (EN-05)
        quality_flag = derive_ads_quality_flag(views, clicks, conv_rate)

        clean_ads_rows.append(
            (
                user_id,
                age,
                age_group,
                gender,
                views,
                clicks,
                conv_rate,
                view_band,
                click_band,
                quality_flag,
            )
        )

    return clean_ads_rows, rejected


def write_rejected_records(
    cur: psycopg2.extensions.cursor,
    run_id: str,
    rejected_records: Sequence[RejectedRecord],
) -> int:
    """Menulis daftar RejectedRecord ke clean.rejected_records."""
    if not rejected_records:
        return 0

    cols = [
        "run_id",
        "source_table",
        "record_identifier",
        "rule_code",
        "rejection_reason",
        "raw_record",
    ]
    rows = [
        (
            run_id,
            r.source_table,
            r.record_identifier,
            r.rule_code,
            r.rejection_reason,
            json.dumps(r.raw_record, ensure_ascii=False, default=str),
        )
        for r in rejected_records
    ]
    return bulk_insert(cur, "clean", "rejected_records", cols, rows)


def run_transform_stage(
    conn: psycopg2.extensions.connection,
    run_id: str,
) -> tuple[int, int, int]:
    """Membaca seluruh tabel raw.*, menjalankan 25 aturan transformasi, dan memuat ke schema clean."""
    from psycopg2.extras import RealDictCursor

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(
            """
            SELECT date, local_name, holiday_name, country_code, fixed, is_global, counties, launch_year, types
            FROM raw.stg_public_holidays
            ORDER BY raw_holiday_id;
            """
        )
        raw_holidays = cur.fetchall()

        cur.execute(
            """
            SELECT invoice_no, customer_id, category, quantity, invoice_date, price, shopping_mall
            FROM raw.stg_sales_raw
            ORDER BY raw_sales_id;
            """
        )
        raw_sales = cur.fetchall()

        cur.execute(
            """
            SELECT customer_id, gender, age, payment_method
            FROM raw.stg_customer_raw
            ORDER BY raw_customer_id;
            """
        )
        raw_customers = cur.fetchall()

        cur.execute(
            """
            SELECT user_id, age, gender, ad_views_per_day, ad_clicks_per_day, purchase_conversion_rate
            FROM raw.stg_ads_raw
            ORDER BY raw_ads_id;
            """
        )
        raw_ads = cur.fetchall()

    total_read = len(raw_holidays) + len(raw_sales) + len(raw_customers) + len(raw_ads)

    clean_holidays, rej_holidays = transform_holiday_records(raw_holidays)
    holiday_lookup = build_holiday_lookup((r[0], r[1], r[3]) for r in clean_holidays)

    clean_sales, rej_sales = transform_sales_and_customers(
        sales_rows=raw_sales,
        customer_rows=raw_customers,
        holiday_lookup=holiday_lookup,
    )
    clean_ads, rej_ads = transform_ads_records(raw_ads)

    all_rejected = rej_holidays + rej_sales + rej_ads

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE clean.clean_holidays, clean.clean_sales, clean.clean_ads, clean.rejected_records;")

        loaded_holidays = bulk_insert(
            cur,
            "clean",
            "clean_holidays",
            ["holiday_date", "holiday_name", "local_name", "holiday_status", "is_global", "counties", "types"],
            clean_holidays,
        )
        loaded_sales = bulk_insert(
            cur,
            "clean",
            "clean_sales",
            [
                "invoice_no",
                "customer_id",
                "invoice_date",
                "category_name",
                "quantity",
                "sales_amount",
                "unit_price",
                "gender",
                "age",
                "age_group",
                "payment_method_name",
                "shopping_mall",
                "holiday_name",
                "holiday_status",
                "day_category",
            ],
            clean_sales,
        )
        loaded_ads = bulk_insert(
            cur,
            "clean",
            "clean_ads",
            [
                "user_id",
                "age",
                "age_group",
                "gender",
                "ad_views_per_day",
                "ad_clicks_per_day",
                "purchase_conversion_rate",
                "view_band",
                "click_band",
                "quality_flag",
            ],
            clean_ads,
        )
        loaded_rejected = write_rejected_records(cur, run_id, all_rejected)

    total_loaded = loaded_holidays + loaded_sales + loaded_ads
    logger.info(
        "Transform selesai: clean_holidays=%d, clean_sales=%d, clean_ads=%d, rejected_records=%d",
        loaded_holidays,
        loaded_sales,
        loaded_ads,
        loaded_rejected,
    )
    return total_read, total_loaded, loaded_rejected
