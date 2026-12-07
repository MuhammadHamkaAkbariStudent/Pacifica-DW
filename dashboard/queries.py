"""Lapisan akses data terpusat untuk Dashboard Pacifica Retail.

ATURAN ARSITEKTUR & RBAC:
- Seluruh koneksi database WAJIB menggunakan role PostgreSQL `role_bi_viewer`.
- Seluruh query WAJIB hanya membaca view analitis pada `schema mart`:
  1. mart.v_sales_performance
  2. mart.v_holiday_sales
  3. mart.v_cross_channel_segment
  4. mart.v_marketing_engagement_summary
"""

from __future__ import annotations

import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

import pandas as pd
import psycopg2
import streamlit as st
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

DASHBOARD_DB_ROLE = "role_bi_viewer"


def _get_setting(key: str, default: str = "") -> str:
    """Membaca konfigurasi dari st.secrets (Streamlit Cloud) dengan fallback ke .env/os.environ."""
    try:
        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        # Normal saat dijalankan lokal/Docker/pytest tanpa berkas .streamlit/secrets.toml
        pass
    return os.getenv(key, default).strip()


def get_viewer_connection() -> psycopg2.extensions.connection:
    """Membuka koneksi read-only ke PostgreSQL khusus menggunakan role_bi_viewer."""
    host = _get_setting("POSTGRES_HOST", "127.0.0.1") or "127.0.0.1"
    port = int(_get_setting("POSTGRES_PORT", "5432") or "5432")
    dbname = _get_setting("POSTGRES_DB")
    db_user = _get_setting("POSTGRES_BI_USER", DASHBOARD_DB_ROLE) or DASHBOARD_DB_ROLE
    password = _get_setting("BI_VIEWER_PW")
    sslmode = _get_setting("POSTGRES_SSLMODE")

    if not dbname or not password:
        raise RuntimeError(
            "Konfigurasi POSTGRES_DB atau BI_VIEWER_PW belum tersedia di .env maupun st.secrets."
        )

    connect_kwargs: dict[str, Any] = {
        "host": host,
        "port": port,
        "dbname": dbname,
        "user": db_user,
        "password": password,
    }
    if sslmode:
        connect_kwargs["sslmode"] = sslmode

    conn = psycopg2.connect(**connect_kwargs)
    conn.set_session(readonly=True, autocommit=True)
    return conn


def _query_df(sql_query: str, params: Sequence[Any] = ()) -> pd.DataFrame:
    """Menjalankan query SELECT berparameter pada schema mart dan mengembalikan DataFrame."""
    conn = get_viewer_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql_query, tuple(params))
            cols = [desc[0] for desc in cur.description]
            rows = cur.fetchall()
    finally:
        conn.close()

    df = pd.DataFrame(rows, columns=cols)
    for col in df.columns:
        if not df.empty and isinstance(df[col].dropna().iloc[0] if not df[col].dropna().empty else None, Decimal):
            df[col] = df[col].astype(float)
    return df


def _build_sales_where_clause(
    start_date: date | None = None,
    end_date: date | None = None,
    years: Sequence[int] | None = None,
    categories: Sequence[str] | None = None,
    genders: Sequence[str] | None = None,
    age_groups: Sequence[str] | None = None,
    payment_methods: Sequence[str] | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = ["1=1"]
    params: list[Any] = []

    if start_date is not None:
        clauses.append("full_date >= %s")
        params.append(start_date)
    if end_date is not None:
        clauses.append("full_date <= %s")
        params.append(end_date)
    if years:
        clauses.append("year = ANY(%s)")
        params.append(list(years))
    if categories:
        clauses.append("category_name = ANY(%s)")
        params.append(list(categories))
    if genders:
        clauses.append("gender = ANY(%s)")
        params.append(list(genders))
    if age_groups:
        clauses.append("age_group = ANY(%s)")
        params.append(list(age_groups))
    if payment_methods:
        clauses.append("payment_method_name = ANY(%s)")
        params.append(list(payment_methods))

    return " AND ".join(clauses), params


def _build_holiday_where_clause(
    start_date: date | None = None,
    end_date: date | None = None,
    years: Sequence[int] | None = None,
    categories: Sequence[str] | None = None,
    holiday_statuses: Sequence[str] | None = None,
    day_categories: Sequence[str] | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = ["1=1"]
    params: list[Any] = []

    if start_date is not None:
        clauses.append("full_date >= %s")
        params.append(start_date)
    if end_date is not None:
        clauses.append("full_date <= %s")
        params.append(end_date)
    if years:
        clauses.append("year = ANY(%s)")
        params.append(list(years))
    if categories:
        clauses.append("category_name = ANY(%s)")
        params.append(list(categories))
    if holiday_statuses:
        clauses.append("holiday_status = ANY(%s)")
        params.append(list(holiday_statuses))
    if day_categories:
        clauses.append("day_category = ANY(%s)")
        params.append(list(day_categories))

    return " AND ".join(clauses), params


# ============================================================================
# 1. METADATA & OPSI FILTER SIDEBAR
# ============================================================================


@st.cache_data(ttl=300, show_spinner=False)
def fetch_filter_options() -> dict[str, Any]:
    """Mengambil daftar nilai unik filter dari view schema mart."""
    conn = get_viewer_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT MIN(full_date), MAX(full_date) FROM mart.v_holiday_sales;")
            min_date, max_date = cur.fetchone()

            cur.execute("SELECT DISTINCT year FROM mart.v_holiday_sales ORDER BY year;")
            years = [int(r[0]) for r in cur.fetchall()]

            cur.execute(
                "SELECT DISTINCT category_name FROM mart.v_holiday_sales ORDER BY category_name;"
            )
            categories = [r[0] for r in cur.fetchall()]

            cur.execute("SELECT DISTINCT gender FROM mart.v_cross_channel_segment ORDER BY gender;")
            genders = [r[0] for r in cur.fetchall()]

            cur.execute(
                """
                SELECT age_group
                FROM (SELECT DISTINCT age_group FROM mart.v_cross_channel_segment) AS t
                ORDER BY
                    CASE age_group
                        WHEN '18-24'   THEN 1
                        WHEN '25-34'   THEN 2
                        WHEN '35-44'   THEN 3
                        WHEN '45-54'   THEN 4
                        WHEN '55-64'   THEN 5
                        WHEN '65-69'   THEN 6
                        WHEN '70+'     THEN 7
                        WHEN 'Unknown' THEN 8
                        ELSE 9
                    END;
                """
            )
            age_groups = [r[0] for r in cur.fetchall()]

            cur.execute(
                "SELECT DISTINCT payment_method_name FROM mart.v_sales_performance ORDER BY payment_method_name;"
            )
            payment_methods = [r[0] for r in cur.fetchall()]

            cur.execute(
                "SELECT DISTINCT holiday_status FROM mart.v_holiday_sales ORDER BY holiday_status;"
            )
            holiday_statuses = [r[0] for r in cur.fetchall()]

            cur.execute(
                "SELECT DISTINCT day_category FROM mart.v_holiday_sales ORDER BY day_category;"
            )
            day_categories = [r[0] for r in cur.fetchall()]
    finally:
        conn.close()

    return {
        "min_date": min_date,
        "max_date": max_date,
        "years": years,
        "categories": categories,
        "genders": genders,
        "age_groups": age_groups,
        "payment_methods": payment_methods,
        "holiday_statuses": holiday_statuses,
        "day_categories": day_categories,
    }


# ============================================================================
# 2. QUERY RINGKASAN EKSEKUTIF (app.py)
# ============================================================================


@st.cache_data(ttl=300, show_spinner=False)
def fetch_executive_kpis() -> dict[str, Any]:
    """Mengambil KPI utama eksekutif yang cocok 100% dengan rekonsiliasi Data Mart."""
    conn = get_viewer_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COUNT(*)::INT                        AS total_invoices,
                    COALESCE(SUM(quantity), 0)::INT      AS total_units,
                    COALESCE(SUM(sales_amount), 0.00)    AS total_revenue_decimal,
                    COALESCE(ROUND(AVG(sales_amount), 2), 0.00) AS avg_order_value
                FROM mart.v_sales_performance;
                """
            )
            inv, units, rev_dec, aov_dec = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COUNT(*)::INT AS dense_rows,
                    COUNT(DISTINCT date_key)::INT AS active_days,
                    COUNT(*) FILTER (WHERE total_invoices = 0 AND total_sales_amount = 0)::INT AS zero_rows
                FROM mart.v_holiday_sales;
                """
            )
            dense_rows, active_days, zero_rows = cur.fetchone()

            cur.execute(
                """
                SELECT
                    COALESCE(SUM(ads_user_count), 0)::INT         AS total_ads_users,
                    COALESCE(SUM(valid_ads_user_count), 0)::INT   AS valid_ads_users,
                    COALESCE(SUM(anomaly_ads_user_count), 0)::INT AS anomaly_ads_users
                FROM mart.v_cross_channel_segment;
                """
            )
            ads_total, ads_valid, ads_anom = cur.fetchone()
    finally:
        conn.close()

    daily_avg = float(rev_dec) / active_days if active_days else 0.0
    return {
        "total_invoices": int(inv),
        "total_units": int(units),
        "total_revenue_exact": str(rev_dec),
        "total_revenue": float(rev_dec),
        "avg_order_value": float(aov_dec),
        "active_days": int(active_days),
        "dense_daily_rows": int(dense_rows),
        "zero_filled_rows": int(zero_rows),
        "avg_daily_revenue": round(daily_avg, 2),
        "total_ads_users": int(ads_total),
        "valid_ads_users": int(ads_valid),
        "anomaly_ads_users": int(ads_anom),
    }


@st.cache_data(ttl=300, show_spinner=False)
def fetch_executive_monthly_sparklines() -> pd.DataFrame:
    """Tren bulanan keseluruhan untuk sparkline kartu KPI & grafik eksekutif."""
    return _query_df(
        """
        SELECT
            DATE_TRUNC('month', full_date)::DATE AS period_start,
            TO_CHAR(DATE_TRUNC('month', full_date), 'YYYY-MM') AS year_month,
            COUNT(*)::INT                        AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT      AS total_units,
            COALESCE(SUM(sales_amount), 0.00)    AS total_revenue,
            ROUND(AVG(sales_amount), 2)          AS avg_order_value,
            COUNT(DISTINCT date_key)::INT        AS days_in_month,
            ROUND(SUM(sales_amount) / NULLIF(COUNT(DISTINCT date_key), 0), 2) AS avg_daily_revenue
        FROM mart.v_sales_performance
        GROUP BY DATE_TRUNC('month', full_date)
        ORDER BY period_start;
        """
    )


# ============================================================================
# 3. QUERY HALAMAN 1: KINERJA PENJUALAN (1_Sales_Performance.py)
# ============================================================================


@st.cache_data(ttl=300, show_spinner=False)
def fetch_filtered_sales_kpis(
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
    payment_methods: tuple[str, ...] = (),
) -> dict[str, Any]:
    where_sql, params = _build_sales_where_clause(
        start_date, end_date, years, categories, genders, age_groups, payment_methods
    )
    sql_query = f"""
        SELECT
            COUNT(*)::INT                                 AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT               AS total_units,
            COALESCE(SUM(sales_amount), 0.00)             AS total_revenue,
            COALESCE(ROUND(AVG(sales_amount), 2), 0.00)   AS avg_order_value,
            COUNT(DISTINCT date_key)::INT                 AS distinct_days
        FROM mart.v_sales_performance
        WHERE {where_sql};
    """
    df = _query_df(sql_query, params)
    row = df.iloc[0]
    days = int(row["distinct_days"])
    rev = float(row["total_revenue"])
    return {
        "total_invoices": int(row["total_invoices"]),
        "total_units": int(row["total_units"]),
        "total_revenue": rev,
        "avg_order_value": float(row["avg_order_value"]),
        "distinct_days": days,
        "avg_daily_revenue": round(rev / days, 2) if days > 0 else 0.0,
    }


@st.cache_data(ttl=300, show_spinner=False)
def fetch_sales_timeseries(
    granularity: str = "Bulanan",
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
    payment_methods: tuple[str, ...] = (),
) -> pd.DataFrame:
    trunc_map = {
        "Harian": ("day", "YYYY-MM-DD"),
        "Mingguan": ("week", "IYYY-\"W\"IW"),
        "Bulanan": ("month", "YYYY-MM"),
        "Kuartalan": ("quarter", "YYYY-\"Q\"Q"),
    }
    trunc_unit, fmt_str = trunc_map.get(granularity, ("month", "YYYY-MM"))
    where_sql, params = _build_sales_where_clause(
        start_date, end_date, years, categories, genders, age_groups, payment_methods
    )
    sql_query = f"""
        SELECT
            DATE_TRUNC('{trunc_unit}', full_date)::DATE AS period_date,
            TO_CHAR(DATE_TRUNC('{trunc_unit}', full_date), '{fmt_str}') AS period_label,
            COUNT(*)::INT                               AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT             AS total_units,
            COALESCE(SUM(sales_amount), 0.00)           AS total_revenue,
            ROUND(AVG(sales_amount), 2)                 AS avg_order_value
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY DATE_TRUNC('{trunc_unit}', full_date)
        ORDER BY period_date;
    """
    return _query_df(sql_query, params)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_sales_by_category(
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
    payment_methods: tuple[str, ...] = (),
) -> pd.DataFrame:
    where_sql, params = _build_sales_where_clause(
        start_date, end_date, years, categories, genders, age_groups, payment_methods
    )
    sql_query = f"""
        SELECT
            category_name,
            MAX(reference_unit_price)         AS reference_unit_price,
            COUNT(*)::INT                     AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT   AS total_units,
            COALESCE(SUM(sales_amount), 0.00) AS total_revenue,
            ROUND(AVG(sales_amount), 2)       AS avg_order_value,
            ROUND(
                100.0 * SUM(sales_amount) / NULLIF(SUM(SUM(sales_amount)) OVER (), 0),
                2
            )                                 AS revenue_share_pct,
            ROUND(
                100.0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0),
                2
            )                                 AS invoice_share_pct
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY category_name
        ORDER BY total_revenue DESC;
    """
    return _query_df(sql_query, params)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_monthly_category_animation(
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
    payment_methods: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Data bulanan per kategori untuk animasi slider bulan Plotly."""
    where_sql, params = _build_sales_where_clause(
        start_date, end_date, years, categories, genders, age_groups, payment_methods
    )
    sql_query = f"""
        SELECT
            TO_CHAR(DATE_TRUNC('month', full_date), 'YYYY-MM') AS year_month,
            category_name,
            COUNT(*)::INT                                      AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT                    AS total_units,
            COALESCE(SUM(sales_amount), 0.00)                  AS total_revenue
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY DATE_TRUNC('month', full_date), category_name
        ORDER BY year_month, total_revenue ASC;
    """
    return _query_df(sql_query, params)


@st.cache_data(ttl=300, show_spinner=False)
def fetch_sales_demography_and_payment(
    selected_category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
    payment_methods: tuple[str, ...] = (),
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Mengambil rincian tren bulanan, demografi, dan metode pembayaran (mendukung drill-down 1 kategori)."""
    effective_cats = (selected_category,) if selected_category else categories
    where_sql, params = _build_sales_where_clause(
        start_date, end_date, years, effective_cats, genders, age_groups, payment_methods
    )

    monthly_df = _query_df(
        f"""
        SELECT
            DATE_TRUNC('month', full_date)::DATE AS period_date,
            TO_CHAR(DATE_TRUNC('month', full_date), 'YYYY-MM') AS year_month,
            COUNT(*)::INT                        AS total_invoices,
            COALESCE(SUM(sales_amount), 0.00)    AS total_revenue
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY DATE_TRUNC('month', full_date)
        ORDER BY period_date;
        """,
        params,
    )

    demo_df = _query_df(
        f"""
        SELECT
            gender,
            age_group,
            COUNT(*)::INT                     AS total_invoices,
            COALESCE(SUM(quantity), 0)::INT   AS total_units,
            COALESCE(SUM(sales_amount), 0.00) AS total_revenue
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY gender, age_group
        ORDER BY
            CASE age_group
                WHEN '18-24'   THEN 1
                WHEN '25-34'   THEN 2
                WHEN '35-44'   THEN 3
                WHEN '45-54'   THEN 4
                WHEN '55-64'   THEN 5
                WHEN '65-69'   THEN 6
                WHEN '70+'     THEN 7
                WHEN 'Unknown' THEN 8
                ELSE 9
            END,
            gender;
        """,
        params,
    )

    pay_df = _query_df(
        f"""
        SELECT
            payment_method_name,
            COUNT(*)::INT                     AS total_invoices,
            COALESCE(SUM(sales_amount), 0.00) AS total_revenue,
            ROUND(
                100.0 * SUM(sales_amount) / NULLIF(SUM(SUM(sales_amount)) OVER (), 0),
                2
            )                                 AS revenue_share_pct
        FROM mart.v_sales_performance
        WHERE {where_sql}
        GROUP BY payment_method_name
        ORDER BY total_revenue DESC;
        """,
        params,
    )

    return monthly_df, demo_df, pay_df


# ============================================================================
# 4. QUERY HALAMAN 2: HARI LIBUR & AKHIR PEKAN (2_Holiday_Sales.py)
# ============================================================================


@st.cache_data(ttl=300, show_spinner=False)
def fetch_holiday_status_summary(
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    holiday_statuses: tuple[str, ...] = (),
    day_categories: tuple[str, ...] = (),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Menghitung rata-rata penjualan & faktur PER HARI KALENDER dari mart.v_holiday_sales (zero-filled)."""
    where_sql, params = _build_holiday_where_clause(
        start_date, end_date, years, categories, holiday_statuses, day_categories
    )

    by_status_df = _query_df(
        f"""
        WITH daily_totals AS (
            SELECT
                date_key,
                full_date,
                holiday_status,
                day_category,
                SUM(total_invoices)::INT         AS day_invoices,
                SUM(total_quantity)::INT         AS day_units,
                SUM(total_sales_amount)          AS day_revenue
            FROM mart.v_holiday_sales
            WHERE {where_sql}
            GROUP BY date_key, full_date, holiday_status, day_category
        )
        SELECT
            holiday_status,
            COUNT(*)::INT                        AS calendar_days,
            COALESCE(SUM(day_invoices), 0)::INT  AS total_invoices,
            COALESCE(SUM(day_units), 0)::INT     AS total_units,
            COALESCE(SUM(day_revenue), 0.00)     AS total_revenue,
            ROUND(AVG(day_invoices), 2)          AS avg_invoices_per_day,
            ROUND(AVG(day_revenue), 2)           AS avg_revenue_per_day
        FROM daily_totals
        GROUP BY holiday_status
        ORDER BY avg_revenue_per_day DESC;
        """,
        params,
    )

    by_matrix_df = _query_df(
        f"""
        WITH daily_totals AS (
            SELECT
                date_key,
                full_date,
                holiday_status,
                day_category,
                SUM(total_invoices)::INT         AS day_invoices,
                SUM(total_quantity)::INT         AS day_units,
                SUM(total_sales_amount)          AS day_revenue
            FROM mart.v_holiday_sales
            WHERE {where_sql}
            GROUP BY date_key, full_date, holiday_status, day_category
        )
        SELECT
            holiday_status,
            day_category,
            COUNT(*)::INT                        AS calendar_days,
            COALESCE(SUM(day_invoices), 0)::INT  AS total_invoices,
            COALESCE(SUM(day_revenue), 0.00)     AS total_revenue,
            ROUND(AVG(day_invoices), 2)          AS avg_invoices_per_day,
            ROUND(AVG(day_revenue), 2)           AS avg_revenue_per_day
        FROM daily_totals
        GROUP BY holiday_status, day_category
        ORDER BY holiday_status, day_category;
        """,
        params,
    )

    return by_status_df, by_matrix_df


@st.cache_data(ttl=300, show_spinner=False)
def fetch_named_holidays_and_categories(
    start_date: date | None = None,
    end_date: date | None = None,
    years: tuple[int, ...] = (),
    categories: tuple[str, ...] = (),
    holiday_statuses: tuple[str, ...] = (),
    day_categories: tuple[str, ...] = (),
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Rincian performa per nama hari libur, kategori pada hari libur, dan daftar baris zero-filled."""
    where_sql, params = _build_holiday_where_clause(
        start_date, end_date, years, categories, holiday_statuses, day_categories
    )

    named_holidays_df = _query_df(
        f"""
        WITH daily_named AS (
            SELECT
                date_key,
                full_date,
                holiday_name,
                holiday_status,
                day_category,
                SUM(total_invoices)::INT AS day_invoices,
                SUM(total_sales_amount)  AS day_revenue
            FROM mart.v_holiday_sales
            WHERE {where_sql} AND holiday_name IS NOT NULL
            GROUP BY date_key, full_date, holiday_name, holiday_status, day_category
        )
        SELECT
            holiday_name,
            holiday_status,
            COUNT(*)::INT                       AS occurrences,
            COALESCE(SUM(day_invoices), 0)::INT AS total_invoices,
            COALESCE(SUM(day_revenue), 0.00)    AS total_revenue,
            ROUND(AVG(day_invoices), 2)         AS avg_invoices_per_day,
            ROUND(AVG(day_revenue), 2)          AS avg_revenue_per_day
        FROM daily_named
        GROUP BY holiday_name, holiday_status
        ORDER BY avg_revenue_per_day DESC;
        """,
        params,
    )

    cat_holiday_df = _query_df(
        f"""
        SELECT
            category_name,
            holiday_status,
            COUNT(DISTINCT date_key)::INT          AS calendar_days,
            COALESCE(SUM(total_invoices), 0)::INT  AS total_invoices,
            COALESCE(SUM(total_sales_amount), 0.00) AS total_revenue,
            ROUND(AVG(total_invoices), 2)          AS avg_invoices_per_day,
            ROUND(AVG(total_sales_amount), 2)      AS avg_revenue_per_day
        FROM mart.v_holiday_sales
        WHERE {where_sql}
        GROUP BY category_name, holiday_status
        ORDER BY category_name, holiday_status;
        """,
        params,
    )

    zero_rows_df = _query_df(
        f"""
        SELECT
            full_date,
            day_name,
            holiday_status,
            day_category,
            category_name,
            total_invoices,
            total_quantity,
            total_sales_amount
        FROM mart.v_holiday_sales
        WHERE {where_sql} AND total_invoices = 0 AND total_sales_amount = 0
        ORDER BY full_date, category_name;
        """,
        params,
    )

    return named_holidays_df, cat_holiday_df, zero_rows_df


# ============================================================================
# 5. QUERY HALAMAN 3: SEGMEN LINTAS KANAL (3_Cross_Channel_Segment.py)
# ============================================================================


@st.cache_data(ttl=300, show_spinner=False)
def fetch_cross_channel_segments(
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
) -> pd.DataFrame:
    """Mengambil 16 segmen demografi lintas kanal dari mart.v_cross_channel_segment."""
    clauses = ["1=1"]
    params: list[Any] = []
    if genders:
        clauses.append("gender = ANY(%s)")
        params.append(list(genders))
    if age_groups:
        clauses.append("age_group = ANY(%s)")
        params.append(list(age_groups))

    where_sql = " AND ".join(clauses)
    return _query_df(
        f"""
        SELECT
            demography_key,
            gender,
            age_group,
            gender || ' (' || age_group || ')' AS segment_label,
            coverage_scope,
            total_invoices,
            total_quantity,
            total_sales_amount,
            COALESCE(avg_invoice_amount, 0.00)          AS avg_invoice_amount,
            COALESCE(sales_amount_share_pct, 0.00)      AS sales_amount_share_pct,
            COALESCE(sales_invoice_share_pct, 0.00)     AS sales_invoice_share_pct,
            ads_user_count,
            valid_ads_user_count,
            anomaly_ads_user_count,
            COALESCE(ads_audience_share_pct, 0.00)       AS ads_audience_share_pct,
            COALESCE(valid_ads_audience_share_pct, 0.00) AS valid_ads_audience_share_pct,
            COALESCE(avg_views_per_day, 0.00)            AS avg_views_per_day,
            COALESCE(avg_clicks_per_day, 0.00)           AS avg_clicks_per_day,
            COALESCE(avg_conversion_rate, 0.00)          AS avg_conversion_rate,
            COALESCE(valid_avg_views_per_day, 0.00)      AS valid_avg_views_per_day,
            COALESCE(valid_avg_clicks_per_day, 0.00)     AS valid_avg_clicks_per_day,
            COALESCE(valid_avg_conversion_rate, 0.00)    AS valid_avg_conversion_rate
        FROM mart.v_cross_channel_segment
        WHERE {where_sql}
        ORDER BY
            CASE age_group
                WHEN '18-24'   THEN 1
                WHEN '25-34'   THEN 2
                WHEN '35-44'   THEN 3
                WHEN '45-54'   THEN 4
                WHEN '55-64'   THEN 5
                WHEN '65-69'   THEN 6
                WHEN '70+'     THEN 7
                WHEN 'Unknown' THEN 8
                ELSE 9
            END,
            gender;
        """,
        params,
    )


@st.cache_data(ttl=300, show_spinner=False)
def fetch_engagement_and_quality_distribution(
    exclude_anomalies: bool = False,
    genders: tuple[str, ...] = (),
    age_groups: tuple[str, ...] = (),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Mengambil distribusi 12 pita engagement dan rincian 4 quality_flag dari mart.v_marketing_engagement_summary."""
    base_clauses = ["1=1"]
    base_params: list[Any] = []
    if genders:
        base_clauses.append("gender = ANY(%s)")
        base_params.append(list(genders))
    if age_groups:
        base_clauses.append("age_group = ANY(%s)")
        base_params.append(list(age_groups))

    base_where = " AND ".join(base_clauses)

    # Rincian 4 quality_flag selalu menampilkan profil kualitas dari filter demografi aktif
    quality_df = _query_df(
        f"""
        SELECT
            quality_flag,
            COALESCE(SUM(ads_user_count), 0)::INT AS ads_user_count,
            ROUND(
                100.0 * SUM(ads_user_count) / NULLIF(SUM(SUM(ads_user_count)) OVER (), 0),
                2
            ) AS user_share_pct,
            ROUND(SUM(sum_views_for_avg)::NUMERIC / NULLIF(SUM(ads_user_count), 0), 2) AS avg_views_per_day,
            ROUND(SUM(sum_clicks_for_avg)::NUMERIC / NULLIF(SUM(ads_user_count), 0), 2) AS avg_clicks_per_day,
            ROUND(SUM(sum_conversion_for_weighted_avg) / NULLIF(SUM(ads_user_count), 0), 2) AS avg_conversion_rate
        FROM mart.v_marketing_engagement_summary
        WHERE {base_where}
        GROUP BY quality_flag
        ORDER BY ads_user_count DESC;
        """,
        base_params,
    )

    eng_clauses = list(base_clauses)
    if exclude_anomalies:
        eng_clauses.append("quality_flag = 'VALID'")
    eng_where = " AND ".join(eng_clauses)

    engagement_df = _query_df(
        f"""
        SELECT
            engagement_level_key,
            view_band,
            click_band,
            level_label,
            COALESCE(SUM(ads_user_count), 0)::INT AS ads_user_count,
            ROUND(
                100.0 * SUM(ads_user_count) / NULLIF(SUM(SUM(ads_user_count)) OVER (), 0),
                2
            ) AS user_share_pct,
            ROUND(SUM(sum_views_for_avg)::NUMERIC / NULLIF(SUM(ads_user_count), 0), 2) AS avg_views_per_day,
            ROUND(SUM(sum_clicks_for_avg)::NUMERIC / NULLIF(SUM(ads_user_count), 0), 2) AS avg_clicks_per_day,
            ROUND(SUM(sum_conversion_for_weighted_avg) / NULLIF(SUM(ads_user_count), 0), 2) AS avg_conversion_rate
        FROM mart.v_marketing_engagement_summary
        WHERE {eng_where}
        GROUP BY engagement_level_key, view_band, click_band, level_label
        ORDER BY
            CASE view_band
                WHEN '0-5'   THEN 1
                WHEN '6-10'  THEN 2
                WHEN '11-15' THEN 3
                WHEN '16-20' THEN 4
                ELSE 5
            END,
            CASE click_band
                WHEN '0-1' THEN 1
                WHEN '2-3' THEN 2
                WHEN '4-5' THEN 3
                ELSE 4
            END;
        """,
        base_params,
    )

    return engagement_df, quality_df
