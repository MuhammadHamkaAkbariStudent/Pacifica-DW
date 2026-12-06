"""Aturan Enrichment (EN-01 s.d. EN-05): age_group, kalender hari libur, day_category, quality_flag, dan band iklan."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Iterable

HOLIDAY_STATUS_PRIORITY: dict[str, int] = {
    "National Holiday": 3,
    "California Holiday": 2,
    "Observance": 1,
    "Non-Holiday": 0,
    "Unknown": -1,
}


def derive_age_group(age: int | None) -> str:
    """EN-01 & EN-02: Memetakan usia ke 8 kelompok DIM_DEMOGRAPHY."""
    if age is None:
        return "Unknown"
    if 18 <= age <= 24:
        return "18-24"
    if 25 <= age <= 34:
        return "25-34"
    if 35 <= age <= 44:
        return "35-44"
    if 45 <= age <= 54:
        return "45-54"
    if 55 <= age <= 64:
        return "55-64"
    if 65 <= age <= 69:
        return "65-69"
    if age >= 70:
        return "70+"
    raise ValueError(f"[EN-01] Usia di luar rentang minimum (>=18): {age}")


def classify_holiday_status(
    is_global: bool,
    counties: list[str] | None,
    types: list[str] | None,
) -> str | None:
    """EN-04: Klasifikasi hari libur relevan AS nasional atau negara bagian California (US-CA).

    Mengembalikan None apabila entri hanya berlaku di negara bagian lain selain California.
    """
    in_california = bool(counties and "US-CA" in counties)
    if not is_global and not in_california:
        return None

    type_set = {str(t) for t in (types or [])}
    is_public_or_bank = bool(type_set & {"Public", "Bank"})

    if not is_public_or_bank:
        return "Observance"
    if is_global:
        return "National Holiday"
    return "California Holiday"


def build_holiday_lookup(
    clean_holidays: Iterable[tuple[date, str, str]],
) -> dict[date, tuple[str, str]]:
    """EN-03 & EN-04: Membangun peta {holiday_date: (combined_holiday_name, top_holiday_status)}.

    Prioritas status: National Holiday > California Holiday > Observance > Non-Holiday.
    Jika terdapat lebih dari satu hari libur pada tanggal yang sama, nama digabung dengan '; '.
    """
    grouped: dict[date, list[tuple[str, str]]] = defaultdict(list)
    for h_date, h_name, h_status in clean_holidays:
        grouped[h_date].append((h_name, h_status))

    lookup: dict[date, tuple[str, str]] = {}
    for h_date, items in grouped.items():
        sorted_items = sorted(
            items,
            key=lambda x: (-HOLIDAY_STATUS_PRIORITY.get(x[1], -1), x[0]),
        )
        top_status = sorted_items[0][1]
        unique_names = list(dict.fromkeys(name for name, _ in sorted_items))
        combined_name = "; ".join(unique_names)
        lookup[h_date] = (combined_name, top_status)

    return lookup


def derive_day_category(dt: date) -> str:
    """EN-04: Menentukan Weekday (Senin-Jumat) vs Weekend (Sabtu-Minggu)."""
    return "Weekend" if dt.isoweekday() in (6, 7) else "Weekday"


def derive_ads_quality_flag(
    ad_views_per_day: int,
    ad_clicks_per_day: int,
    purchase_conversion_rate: Decimal,
) -> str:
    """EN-05: Menandai anomali perilaku iklan dengan 4 label saling eksklusif tanpa membuang baris."""
    if ad_views_per_day == 0 and ad_clicks_per_day > 0:
        return "ZERO_VIEWS_WITH_CLICKS"
    if ad_views_per_day > 0 and ad_clicks_per_day > ad_views_per_day:
        return "CLICKS_GT_VIEWS"
    if purchase_conversion_rate > Decimal("0") and ad_clicks_per_day == 0:
        return "CONVERSION_WITHOUT_CLICKS"
    return "VALID"


def derive_engagement_bands(ad_views_per_day: int, ad_clicks_per_day: int) -> tuple[str, str]:
    """EN-05: Memetakan views (0-20) dan clicks (0-5) ke pita DIM_ENGAGEMENT_LEVEL."""
    if 0 <= ad_views_per_day <= 5:
        view_band = "0-5"
    elif 6 <= ad_views_per_day <= 10:
        view_band = "6-10"
    elif 11 <= ad_views_per_day <= 15:
        view_band = "11-15"
    elif 16 <= ad_views_per_day <= 20:
        view_band = "16-20"
    else:
        raise ValueError(f"[EN-05] ad_views_per_day di luar rentang 0-20: {ad_views_per_day}")

    if 0 <= ad_clicks_per_day <= 1:
        click_band = "0-1"
    elif 2 <= ad_clicks_per_day <= 3:
        click_band = "2-3"
    elif 4 <= ad_clicks_per_day <= 5:
        click_band = "4-5"
    else:
        raise ValueError(f"[EN-05] ad_clicks_per_day di luar rentang 0-5: {ad_clicks_per_day}")

    return view_band, click_band
