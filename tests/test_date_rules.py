"""Pengujian unit aturan tanggal CL-03, perhitungan penjualan FM-02, quality_flag EN-05,
fallback API hari libur, serta bukti pencatatan data invalid ke clean.rejected_records.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest

from etl.extract.holiday_api_extractor import fetch_or_load_holidays
from etl.transform.cleaner import parse_mixed_invoice_date
from etl.transform.enricher import build_holiday_lookup, derive_ads_quality_flag
from etl.transform.formatter import compute_sales_amounts
from etl.transform.validator import (
    transform_ads_records,
    transform_sales_and_customers,
    write_rejected_records,
)
from etl.utils.db import PROJECT_ROOT, get_etl_connection


@pytest.mark.parametrize(
    ("raw_str", "expected_date"),
    [
        # Bagian kedua > 12 -> MM/DD/YYYY
        ("05/16/2021", date(2021, 5, 16)),
        ("12/25/2022", date(2022, 12, 25)),
        ("01/13/2021", date(2021, 1, 13)),
        ("10/24/2021", date(2021, 10, 24)),
        # Bagian kedua <= 12 (termasuk ambigu & DD > 12) -> DD/MM/YYYY
        ("05/08/2022", date(2022, 8, 5)),
        ("12/12/2021", date(2021, 12, 12)),
        ("09/11/2021", date(2021, 11, 9)),
        ("24/05/2022", date(2022, 5, 24)),
        ("08/03/2023", date(2023, 3, 8)),
        ("01/01/2021", date(2021, 1, 1)),
        # Format ISO & whitespace
        ("  2022-07-31  ", date(2022, 7, 31)),
    ],
)
def test_cl03_mixed_invoice_date_parsing(raw_str: str, expected_date: date) -> None:
    assert parse_mixed_invoice_date(raw_str) == expected_date


@pytest.mark.parametrize(
    "bad_date",
    [
        None,
        "",
        "   ",
        "20210101",
        "13/25/2021",  # p2=25 > 12 -> month=13 invalid
        "31/02/2021",  # 31 Feb invalid
        "ab/cd/2021",
        "01/02/21",    # tahun 2 digit ditolak
    ],
)
def test_cl03_rejects_invalid_dates(bad_date: str | None) -> None:
    with pytest.raises(ValueError, match=r"\[CL-03\]"):
        parse_mixed_invoice_date(bad_date)


def test_fm02_sales_amount_equals_price_not_multiplied() -> None:
    """Aturan keras: sales_amount = price (JANGAN dikali quantity); unit_price = price / quantity."""
    sales_amount, unit_price = compute_sales_amounts(price=Decimal("1500.40"), quantity=5)
    assert sales_amount == Decimal("1500.40")
    assert unit_price == Decimal("300.08")


def test_en05_mutually_exclusive_ads_quality_flags() -> None:
    assert derive_ads_quality_flag(0, 2, Decimal("10.00")) == "ZERO_VIEWS_WITH_CLICKS"
    assert derive_ads_quality_flag(2, 4, Decimal("10.00")) == "CLICKS_GT_VIEWS"
    assert derive_ads_quality_flag(5, 0, Decimal("12.50")) == "CONVERSION_WITHOUT_CLICKS"
    assert derive_ads_quality_flag(5, 2, Decimal("12.50")) == "VALID"
    assert derive_ads_quality_flag(0, 0, Decimal("0.00")) == "VALID"


def test_holiday_priority_and_semicolon_merge() -> None:
    raw_clean_holidays = [
        (date(2021, 10, 11), "Indigenous Peoples' Day", "California Holiday"),
        (date(2021, 10, 11), "Columbus Day", "National Holiday"),
        (date(2021, 2, 12), "Lincoln's Birthday", "Observance"),
    ]
    lookup = build_holiday_lookup(raw_clean_holidays)
    assert lookup[date(2021, 10, 11)] == (
        "Columbus Day; Indigenous Peoples' Day",
        "National Holiday",
    )
    assert lookup[date(2021, 2, 12)] == ("Lincoln's Birthday", "Observance")


def test_holiday_extractor_offline_fallback() -> None:
    """Jika API Nager.Date gagal setelah retry habis, otomatis fallback ke cache JSON lokal."""
    cache_path: Path = PROJECT_ROOT / "data" / "raw" / "external" / "holidays_us_2021_2023.json"
    assert cache_path.exists()

    with patch("etl.extract.holiday_api_extractor.requests.get", side_effect=ConnectionError("offline")):
        records, source = fetch_or_load_holidays(
            years=(2021, 2022, 2023),
            cache_path=cache_path,
            max_retries=2,
            base_delay=0.01,
        )

    assert len(records) >= 45
    assert "holidays_us_2021_2023.json" in source


def test_invalid_records_quarantined_into_rejected_records_table() -> None:
    """Membuktikan baris invalid tertangkap dengan rule_code tepat dan masuk ke clean.rejected_records."""
    customers = [
        {"customer_id": "C1", "gender": "Female", "age": "29", "payment_method": "Cash"},
        {"customer_id": "C2", "gender": "Female", "age": None, "payment_method": "Credit Card"},
        {"customer_id": "C3", "gender": "Robot", "age": "30", "payment_method": "Cash"},  # VL-06
    ]
    sales = [
        # Baris valid (termasuk age None -> Unknown)
        {
            "invoice_no": "I2",
            "customer_id": "C2",
            "category": "Clothing",
            "quantity": "2",
            "invoice_date": "05/08/2022",
            "price": "600.16",
            "shopping_mall": "Del Amo Fashion Center",
        },
        # Tanggal di luar rentang (VL-05) + C1 jadi yatim tanpa transaksi valid
        {
            "invoice_no": "I1",
            "customer_id": "C1",
            "category": "Books",
            "quantity": "1",
            "invoice_date": "01/01/2025",
            "price": "15.15",
            "shopping_mall": "The Grove",
        },
    ]
    ads = [
        # Baris invalid rentang views > 20 (VL-07)
        {
            "user_id": "99901",
            "age": "25",
            "gender": "Male",
            "ad_views_per_day": "99",
            "ad_clicks_per_day": "2",
            "purchase_conversion_rate": "10.0",
        }
    ]

    clean_sales, rej_sales = transform_sales_and_customers(sales, customers, holiday_lookup={})
    clean_ads, rej_ads = transform_ads_records(ads)
    all_rejected = rej_sales + rej_ads

    assert len(clean_sales) == 1
    assert clean_sales[0][9] == "Unknown"  # age_group untuk C2
    assert clean_sales[0][11] == "Golden Bay Galleria"
    assert len(clean_ads) == 0

    rule_codes = {r.rule_code for r in all_rejected}
    assert {"VL-06", "VL-05", "VL-01", "VL-07"}.issubset(rule_codes)

    # Buktikan penulisan nyata ke clean.rejected_records di PostgreSQL lalu ROLLBACK agar tetap bersih
    conn = get_etl_connection()
    try:
        with conn.cursor() as cur:
            written = write_rejected_records(cur, "pytest_quarantine_run", all_rejected)
            assert written == len(all_rejected)
            cur.execute(
                "SELECT COUNT(*) FROM clean.rejected_records WHERE run_id = 'pytest_quarantine_run';"
            )
            assert cur.fetchone()[0] == len(all_rejected)
        conn.rollback()
    finally:
        conn.close()
