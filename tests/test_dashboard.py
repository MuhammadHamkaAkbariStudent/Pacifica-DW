"""Pengujian otomatis Dashboard Streamlit + Plotly (Tahap 4):
1. Audit statis isolasi RBAC (hanya role_bi_viewer & schema mart, tanpa akses raw/clean/dw/file).
2. Rekonsiliasi output dashboard/queries.py terhadap angka mutlak Data Warehouse.
3. Headless UI & uji interaksi widget menggunakan streamlit.testing.v1.AppTest pada ke-4 halaman.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = PROJECT_ROOT / "dashboard"
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import queries as dash_queries  # noqa: E402


def test_dashboard_static_rbac_and_schema_isolation() -> None:
    """Seluruh kode di dashboard/ dilarang menyentuh raw/clean/dw/audit, role lain, atau file mentah."""
    py_files = list(DASHBOARD_DIR.rglob("*.py"))
    assert len(py_files) >= 6

    forbidden_tokens = [
        "raw.",
        "clean.",
        "dw.",
        "audit.",
        "role_dba",
        "role_etl_pipeline",
        "role_data_analyst",
        "read_excel",
        "read_csv",
    ]

    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in content, f"Token terlarang {token!r} ditemukan pada {py_file.name}"

    assert dash_queries.DASHBOARD_DB_ROLE == "role_bi_viewer"


def test_dashboard_queries_reconcile_100_percent() -> None:
    """Memastikan seluruh query dashboard cocok 100% dengan target rekonsiliasi Data Warehouse."""
    kpis = dash_queries.fetch_executive_kpis()
    assert kpis["total_invoices"] == 99_457
    assert kpis["total_revenue_exact"] == "68551365.91"
    assert abs(kpis["total_revenue"] - 68_551_365.91) < 0.01
    assert kpis["active_days"] == 797
    assert kpis["dense_daily_rows"] == 6_376
    assert kpis["zero_filled_rows"] == 5
    assert kpis["total_ads_users"] == 10_000
    assert kpis["valid_ads_users"] == 7_157
    assert kpis["anomaly_ads_users"] == 2_843

    # Cek 8 kategori penjualan
    cat_df = dash_queries.fetch_sales_by_category()
    assert len(cat_df) == 8
    assert int(cat_df["total_invoices"].sum()) == 99_457
    assert abs(float(cat_df["total_revenue"].sum()) - 68_551_365.91) < 0.01

    # Cek drill-down Clothing (34.487 transaksi)
    _, demo_cloth, pay_cloth = dash_queries.fetch_sales_demography_and_payment(
        selected_category="Clothing"
    )
    assert int(demo_cloth["total_invoices"].sum()) == 34_487
    assert int(pay_cloth["total_invoices"].sum()) == 34_487

    # Cek ringkasan hari libur & 5 baris zero-filled
    by_status_df, _ = dash_queries.fetch_holiday_status_summary()
    _, _, zero_df = dash_queries.fetch_named_holidays_and_categories()
    assert int(by_status_df["calendar_days"].sum()) == 797
    assert int(by_status_df["total_invoices"].sum()) == 99_457
    assert len(zero_df) == 5

    # Cek lintas kanal & toggle quality_flag
    seg_df = dash_queries.fetch_cross_channel_segments()
    assert len(seg_df) == 16
    assert int(seg_df["ads_user_count"].sum()) == 10_000
    assert int(seg_df["valid_ads_user_count"].sum()) == 7_157

    eng_all, qual_all = dash_queries.fetch_engagement_and_quality_distribution(exclude_anomalies=False)
    eng_valid, _ = dash_queries.fetch_engagement_and_quality_distribution(exclude_anomalies=True)
    assert len(eng_all) == 12
    assert int(eng_all["ads_user_count"].sum()) == 10_000
    assert len(eng_valid) == 12
    assert int(eng_valid["ads_user_count"].sum()) == 7_157
    assert len(qual_all) == 4


def test_apptest_executive_overview_and_currency_reset() -> None:
    """Headless UI test untuk dashboard/app.py beserta toggle USD/IDR dan Reset Filter."""
    at = AppTest.from_file(str(DASHBOARD_DIR / "app.py"), default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    assert len(at.metric) == 6
    assert at.metric[0].value == "$68,551,365.91"
    assert at.metric[1].value == "99,457"
    assert at.metric[5].value == "10,000 User"

    # Ubah mata uang ke IDR (Rp) -> tampilan berubah di UI, lalu klik Reset Semua Filter
    at.session_state["ui_currency"] = "IDR (Rp)"
    at.run()
    assert len(at.exception) == 0
    assert at.metric[0].value.startswith("Rp ")

    at.button(key="reset_exec_home").click().run()
    assert len(at.exception) == 0
    assert at.metric[0].value == "$68,551,365.91"


def test_apptest_sales_performance_filters_and_drilldown() -> None:
    """Headless UI test untuk pages/1_Sales_Performance.py termasuk filter, drill-down, & Reset."""
    at = AppTest.from_file(
        str(DASHBOARD_DIR / "pages" / "1_Sales_Performance.py"),
        default_timeout=30,
    )
    at.run()
    assert len(at.exception) == 0
    assert at.metric[0].value == "$68,551,365.91"
    assert at.metric[1].value == "99,457"

    # Simulasikan preset Periode Waktu = 2022 & drill-down kategori Clothing
    at.session_state["sp_period_mode"] = "2022"
    at.run()
    assert len(at.exception) == 0
    assert at.metric[1].value != "99,457"

    # Simulasikan mode Kustom saat baru memilih 1 tanggal (tuple panjang 1) -> tidak boleh error
    at.session_state["sp_period_mode"] = "Kustom"
    at.session_state["sp_custom_dates"] = (date(2022, 6, 1),)
    at.run()
    assert len(at.exception) == 0

    at.session_state["sp_drill_cat"] = "Clothing"
    at.run()
    assert len(at.exception) == 0

    # Klik tombol Reset Semua Filter -> kembali ke angka rekonsiliasi penuh
    at.button(key="reset_sales_page").click().run()
    assert len(at.exception) == 0
    assert at.session_state["sp_period_mode"] == "Semua"
    assert at.metric[0].value == "$68,551,365.91"
    assert at.metric[1].value == "99,457"


def test_apptest_holiday_sales_and_what_if_simulator() -> None:
    """Headless UI test untuk pages/2_Holiday_Sales.py termasuk slider Mini What-If Simulator."""
    at = AppTest.from_file(
        str(DASHBOARD_DIR / "pages" / "2_Holiday_Sales.py"),
        default_timeout=30,
    )
    at.run()
    assert len(at.exception) == 0
    assert at.metric[0].value == "797 Hari"
    assert at.metric[4].value == "5 Baris"

    initial_added_rev = at.metric[5].value
    at.slider(key="hs_whatif_hol_pct").set_value(35).run()
    assert len(at.exception) == 0
    assert at.metric[5].value != initial_added_rev


def test_apptest_cross_channel_default_and_quality_toggle() -> None:
    """Headless UI test untuk pages/3_Cross_Channel_Segment.py: default 10.000 user -> toggle 7.157 VALID."""
    at = AppTest.from_file(
        str(DASHBOARD_DIR / "pages" / "3_Cross_Channel_Segment.py"),
        default_timeout=30,
    )
    at.run()
    assert len(at.exception) == 0
    # Default awal wajib menampilkan 10.000 user agar selaras rekonsiliasi DW
    assert at.metric[1].value == "99,457"
    assert at.metric[2].value == "10,000 User"
    assert at.metric[3].value == "2,843 User"

    # Pindah ke mode Hanya Data Valid (7,157 user)
    at.session_state["cc_ads_mode"] = "Hanya Data Valid (7,157 user)"
    at.run()
    assert len(at.exception) == 0
    assert at.metric[2].value == "7,157 User"

    # Reset kembali ke default 10.000 user
    at.button(key="reset_cross_channel_page").click().run()
    assert len(at.exception) == 0
    assert at.metric[2].value == "10,000 User"
