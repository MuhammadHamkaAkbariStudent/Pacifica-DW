"""Aturan Cleaning (CL-01 s.d. CL-06) untuk data penjualan, pelanggan, iklan, dan hari libur."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

CANONICAL_CATEGORIES = {
    "clothing": "Clothing",
    "cosmetics": "Cosmetics",
    "food & beverage": "Food & Beverage",
    "toys": "Toys",
    "shoes": "Shoes",
    "souvenir": "Souvenir",
    "technology": "Technology",
    "books": "Books",
}

CANONICAL_GENDERS = {
    "female": "Female",
    "male": "Male",
}

CANONICAL_PAYMENT_METHODS = {
    "cash": "Cash",
    "credit card": "Credit Card",
    "debit card": "Debit Card",
}

TARGET_MALL_NAME = "Golden Bay Galleria"


def clean_text(val: str | None) -> str | None:
    """CL-04: Trim spasi berlebih; kembalikan None bila kosong."""
    if val is None:
        return None
    cleaned = re.sub(r"\s+", " ", str(val).strip())
    return cleaned if cleaned != "" else None


def normalize_category(val: str | None) -> str | None:
    """CL-04: Normalisasi kapitalisasi baku nama kategori produk."""
    cleaned = clean_text(val)
    if cleaned is None:
        return None
    return CANONICAL_CATEGORIES.get(cleaned.lower(), cleaned)


def normalize_gender(val: str | None) -> str | None:
    """CL-04: Normalisasi kapitalisasi baku gender."""
    cleaned = clean_text(val)
    if cleaned is None:
        return None
    return CANONICAL_GENDERS.get(cleaned.lower(), cleaned)


def normalize_payment_method(val: str | None) -> str | None:
    """CL-04: Normalisasi kapitalisasi baku metode pembayaran."""
    cleaned = clean_text(val)
    if cleaned is None:
        return None
    return CANONICAL_PAYMENT_METHODS.get(cleaned.lower(), cleaned)


def standardize_shopping_mall(val: str | None) -> str | None:
    """CL-05: Seragamkan nama pusat perbelanjaan yang valid menjadi 'Golden Bay Galleria'."""
    cleaned = clean_text(val)
    if cleaned is None:
        return None
    return TARGET_MALL_NAME


def parse_mixed_invoice_date(raw_date: str | None) -> date:
    """CL-03: Parsing tanggal campuran pada kolom 'invoice date'.

    Aturan keras:
    - Jika format ISO YYYY-MM-DD / YYYY/MM/DD (bagian pertama 4 digit): baca YYYY-MM-DD.
    - Untuk format A/B/YYYY (atau A-B-YYYY):
        * Jika bagian kedua (B) > 12 -> baca sebagai MM/DD/YYYY (month=A, day=B).
        * Sisanya (bagian kedua <= 12, termasuk ambigu) -> baca sebagai DD/MM/YYYY (day=A, month=B).
    """
    cleaned = clean_text(raw_date)
    if cleaned is None:
        raise ValueError("[CL-03] Nilai invoice_date kosong.")

    # Hilangkan komponen waktu jika ada (mis. '2021-01-01 00:00:00')
    date_part = cleaned.split(" ")[0]
    sep = "/" if "/" in date_part else ("-" if "-" in date_part else None)
    if sep is None:
        raise ValueError(f"[CL-03] Format tanggal tidak dikenali: {raw_date!r}")

    parts = date_part.split(sep)
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError(f"[CL-03] Komponen tanggal harus 3 bilangan bulat positif: {raw_date!r}")

    if len(parts[0]) == 4:
        year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
    elif len(parts[2]) == 4:
        p1, p2, year = int(parts[0]), int(parts[1]), int(parts[2])
        if p2 > 12:
            month, day = p1, p2
        else:
            day, month = p1, p2
    else:
        raise ValueError(f"[CL-03] Tahun harus 4 digit: {raw_date!r}")

    try:
        return date(year, month, day)
    except ValueError as exc:
        raise ValueError(f"[CL-03] Tanggal kalender tidak valid ({raw_date!r}): {exc}") from exc


def parse_optional_age(raw_age: str | None) -> int | None:
    """CL-01 & CL-06: Konversi age opsional (NULL pada customer dipetakan ke Unknown, tidak dibuang)."""
    cleaned = clean_text(raw_age)
    if cleaned is None:
        return None
    try:
        dec = Decimal(cleaned)
        if dec != dec.to_integral_value():
            raise ValueError("Age bukan bilangan bulat")
        return int(dec)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"[CL-06] Nilai age bukan integer valid: {raw_age!r}") from exc


def parse_strict_int(raw_val: str | None, field_name: str) -> int:
    """CL-06: Konversi string ke integer secara ketat."""
    cleaned = clean_text(raw_val)
    if cleaned is None:
        raise ValueError(f"[CL-01] Kolom wajib '{field_name}' kosong.")
    try:
        dec = Decimal(cleaned)
        if dec != dec.to_integral_value():
            raise ValueError("Bukan bilangan bulat")
        return int(dec)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"[CL-06] Kolom '{field_name}' bukan integer valid: {raw_val!r}") from exc


def parse_strict_decimal(raw_val: str | None, field_name: str) -> Decimal:
    """CL-06: Konversi string ke Decimal presisi tanpa galat floating-point."""
    cleaned = clean_text(raw_val)
    if cleaned is None:
        raise ValueError(f"[CL-01] Kolom wajib '{field_name}' kosong.")
    try:
        val = Decimal(cleaned)
        if not val.is_finite():
            raise ValueError("Nilai non-finite")
        return val
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"[CL-06] Kolom '{field_name}' bukan numerik valid: {raw_val!r}") from exc
