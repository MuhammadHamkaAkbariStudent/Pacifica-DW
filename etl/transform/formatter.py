"""Aturan Formatting (FM-01 s.d. FM-05) untuk perhitungan metrik dan atribut kalender."""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

TWO_PLACES = Decimal("0.01")


def compute_sales_amounts(price: Decimal, quantity: int) -> tuple[Decimal, Decimal]:
    """FM-02: Aturan keras perhitungan penjualan.

    Kolom `price` pada sumber adalah total nilai baris, BUKAN harga satuan.
    - sales_amount = price (JANGAN dikali quantity)
    - unit_price   = price / quantity
    """
    if quantity <= 0:
        raise ValueError(f"[VL-02] quantity harus > 0, diterima: {quantity}")
    sales_amount = price.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    unit_price = (price / Decimal(quantity)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
    return sales_amount, unit_price


def format_date_key(dt: date) -> int:
    """FM-03: Mengubah objek date menjadi integer YYYYMMDD."""
    return dt.year * 10000 + dt.month * 100 + dt.day


def build_dim_date_row(dt: date, holiday_name: str | None) -> tuple[Any, ...]:
    """FM-04: Menyusun baris atribut kalender lengkap untuk dw.dim_date (tanpa holiday_status)."""
    date_key = format_date_key(dt)
    year = dt.year
    quarter = (dt.month - 1) // 3 + 1
    month = dt.month
    month_name = dt.strftime("%B")
    day = dt.day
    day_of_week = dt.isoweekday()  # 1 = Monday .. 7 = Sunday
    day_name = dt.strftime("%A")
    is_weekend = day_of_week in (6, 7)
    return (
        date_key,
        dt,
        year,
        quarter,
        month,
        month_name,
        day,
        day_of_week,
        day_name,
        is_weekend,
        holiday_name,
    )


def format_conversion_rate(rate: Decimal) -> Decimal:
    """FM-05: Menyimpan purchase_conversion_rate apa adanya (NUMERIC(6,2), non-aditif)."""
    return rate.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)
