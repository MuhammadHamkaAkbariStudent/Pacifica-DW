"""Ekstraktor Nager.Date Public Holiday API (v3) dengan retry, validasi VL-08, dan fallback cache JSON."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Sequence

import psycopg2
import requests

from etl.utils.db import PROJECT_ROOT, bulk_insert
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.extract.holiday_api")

NAGER_API_TEMPLATE = "https://date.nager.at/api/v3/PublicHolidays/{year}/US"
DEFAULT_CACHE_JSON = PROJECT_ROOT / "data" / "raw" / "external" / "holidays_us_2021_2023.json"
DEFAULT_YEARS = (2021, 2022, 2023)


def validate_holiday_payload(
    records: list[dict[str, Any]],
    expected_years: Sequence[int] = DEFAULT_YEARS,
) -> None:
    """Aturan VL-08: pastikan payload JSON valid, tidak kosong, dan mencakup lengkap seluruh tahun target."""
    if not isinstance(records, list) or len(records) == 0:
        raise ValueError("[VL-08] Payload hari libur harus berupa list JSON non-kosong.")

    required_keys = {"date", "localName", "name", "countryCode", "global", "types"}
    years_found: set[int] = set()

    for idx, item in enumerate(records):
        if not isinstance(item, dict):
            raise ValueError(f"[VL-08] Elemen indeks {idx} bukan objek JSON.")
        missing = required_keys - set(item.keys())
        if missing:
            raise ValueError(f"[VL-08] Field wajib hilang pada indeks {idx}: {missing}")
        date_str = str(item.get("date", ""))
        if len(date_str) < 4 or not date_str[:4].isdigit():
            raise ValueError(f"[VL-08] Format tanggal tidak valid pada indeks {idx}: {date_str!r}")
        years_found.add(int(date_str[:4]))

    missing_years = set(expected_years) - years_found
    if missing_years:
        raise ValueError(
            f"[VL-08] Data hari libur tidak lengkap; tahun yang hilang: {sorted(missing_years)}"
        )


def _fetch_year_with_retry(year: int, max_retries: int = 3, base_delay: float = 1.0) -> list[dict[str, Any]]:
    url = NAGER_API_TEMPLATE.format(year=year)
    last_exc: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code} dari {url}")
            payload = resp.json()
            if not isinstance(payload, list) or len(payload) == 0:
                raise ValueError(f"Payload tahun {year} kosong atau bukan JSON array")
            return payload
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Percobaan %d/%d gagal memanggil %s: %s",
                attempt,
                max_retries,
                url,
                exc,
            )
            if attempt < max_retries:
                time.sleep(base_delay * (2 ** (attempt - 1)))

    raise RuntimeError(f"Gagal memanggil Nager.Date API untuk tahun {year} setelah {max_retries} percobaan: {last_exc}")


def fetch_or_load_holidays(
    years: Sequence[int] = DEFAULT_YEARS,
    cache_path: Path = DEFAULT_CACHE_JSON,
    max_retries: int = 3,
    base_delay: float = 1.0,
) -> tuple[list[dict[str, Any]], str]:
    """Memanggil API Nager.Date v3; jika gagal setelah retry habis, fallback ke cache JSON lokal."""
    try:
        combined: list[dict[str, Any]] = []
        for year in years:
            year_data = _fetch_year_with_retry(year, max_retries=max_retries, base_delay=base_delay)
            combined.extend(year_data)

        validate_holiday_payload(combined, expected_years=years)
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps(combined, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as cache_err:
            logger.warning("Melewati penulisan cache %s (mount read-only): %s", cache_path.name, cache_err)
        logger.info(
            "Berhasil mengambil %d entri hari libur dari Nager.Date API v3",
            len(combined),
        )
        return combined, "nager_api_v3"
    except Exception as api_exc:
        logger.warning(
            "API Nager.Date tidak dapat dijangkau (%s). Beralih ke fallback cache lokal: %s",
            api_exc,
            cache_path,
        )
        if not cache_path.exists():
            raise RuntimeError(
                f"API gagal ({api_exc}) dan berkas fallback cache tidak ditemukan di {cache_path}"
            ) from api_exc

        cached_data = json.loads(cache_path.read_text(encoding="utf-8"))
        validate_holiday_payload(cached_data, expected_years=years)
        rel_source = (
            cache_path.relative_to(PROJECT_ROOT).as_posix()
            if cache_path.is_relative_to(PROJECT_ROOT)
            else str(cache_path)
        )
        logger.info("Berhasil memuat %d entri hari libur dari cache fallback %s", len(cached_data), rel_source)
        return cached_data, rel_source


def extract_public_holidays(
    conn: psycopg2.extensions.connection,
    years: Sequence[int] = DEFAULT_YEARS,
    cache_path: Path = DEFAULT_CACHE_JSON,
    max_retries: int = 3,
    base_delay: float = 1.0,
) -> tuple[int, int]:
    """Mengekstrak hari libur publik AS 2021-2023 ke raw.stg_public_holidays."""
    records, source_label = fetch_or_load_holidays(
        years=years,
        cache_path=cache_path,
        max_retries=max_retries,
        base_delay=base_delay,
    )

    rows = [
        (
            str(item.get("date")) if item.get("date") is not None else None,
            str(item.get("localName")) if item.get("localName") is not None else None,
            str(item.get("name")) if item.get("name") is not None else None,
            str(item.get("countryCode")) if item.get("countryCode") is not None else None,
            str(item.get("fixed")) if item.get("fixed") is not None else None,
            str(item.get("global")) if item.get("global") is not None else None,
            json.dumps(item.get("counties")) if item.get("counties") is not None else None,
            str(item.get("launchYear")) if item.get("launchYear") is not None else None,
            json.dumps(item.get("types")) if item.get("types") is not None else None,
            json.dumps(item, ensure_ascii=False),
            source_label,
        )
        for item in records
    ]

    target_cols = [
        "date",
        "local_name",
        "holiday_name",
        "country_code",
        "fixed",
        "is_global",
        "counties",
        "launch_year",
        "types",
        "raw_payload",
        "_source_file",
    ]

    with conn.cursor() as cur:
        cur.execute("TRUNCATE TABLE raw.stg_public_holidays;")
        loaded = bulk_insert(cur, "raw", "stg_public_holidays", target_cols, rows)

    logger.info("Extracted %d rows (%s) -> raw.stg_public_holidays", loaded, source_label)
    return len(rows), loaded
