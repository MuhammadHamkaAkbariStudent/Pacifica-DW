"""Komponen UI, desain tema Plotly, navigasi Material, kontrol mata uang USD/IDR,
Reset Filter, kotak insight 4-tahap berwarna lembut, serta tombol ekspor CSV.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Palet warna konsisten & ramah buta warna (Pacifica Ocean Light Theme)
PALETTE = {
    "teal": "#0F766E",
    "teal_dark": "#115E59",
    "navy": "#1E3A8A",
    "amber": "#D97706",
    "coral": "#DC2626",
    "sky": "#0284C7",
    "violet": "#6D28D9",
    "emerald": "#059669",
    "slate": "#64748B",
}

CATEGORY_COLOR_SEQUENCE = [
    "#0F766E",
    "#1E3A8A",
    "#0284C7",
    "#D97706",
    "#059669",
    "#6D28D9",
    "#DC2626",
    "#64748B",
]

DEFAULT_IDR_RATE = 16_000


def inject_custom_css() -> None:
    """Menyuntikkan CSS ringan untuk hierarki warna lembut, panel berdimensi, dan metrik tanpa terpotong."""
    st.markdown(
        """
<style>
/* Pastikan latar kanvas & penghapusan nav bawaan aktif instan meski config.toml belum direstart */
.stApp {
    background-color: #EEF3F7;
}
[data-testid="stSidebarNav"] {
    display: none !important;
}
.block-container {
    padding-top: 1.25rem;
    padding-bottom: 2.5rem;
}

/* Sidebar Pacifica Ocean (Deep Navy-Teal) dengan input putih kontras tinggi */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0F3D5E 0%, #0E5A64 55%, #0F766E 100%);
    border-right: 1px solid #0B304A;
}
[data-testid="stSidebarHeader"] {
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    padding-bottom: 0.75rem !important;
    margin-bottom: 0.65rem !important;
    border-bottom: 1px solid rgba(255, 255, 255, 0.20);
}
[data-testid="stSidebarHeader"]::before {
    content: "Pacifica Retail BI";
    font-size: 1.05rem;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: -0.01em;
    white-space: nowrap;
}
[data-testid="stSidebarCollapseButton"] button,
[data-testid="stSidebarCollapseButton"] button *,
[data-testid="stSidebarHeader"] button,
[data-testid="stSidebarHeader"] button *,
[data-testid="stSidebar"] [data-testid="stTooltipIcon"] svg {
    color: #FFFFFF !important;
    fill: #FFFFFF !important;
}
[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2,
[data-testid="stSidebar"] h3,
[data-testid="stSidebar"] h4,
[data-testid="stSidebar"] h5,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] span,
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {
    color: #F8FAFC !important;
}
[data-testid="stSidebar"] .stCaption,
[data-testid="stSidebar"] .stCaption p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
    color: #FFFFFF !important;
    opacity: 1 !important;
    font-size: 0.82rem !important;
}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] code {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    font-weight: 700 !important;
    padding: 0.12rem 0.35rem !important;
    border-radius: 4px !important;
}
[data-testid="stSidebar"] [data-testid="stSlider"] [data-testid="stSliderThumbValue"],
[data-testid="stSidebar"] [data-testid="stSlider"] [data-testid="stSliderTickBar"] {
    color: #FFFFFF !important;
    font-weight: 700 !important;
    opacity: 1 !important;
}
[data-testid="stSidebar"] [data-testid="stSlider"] div:has(> div > [data-testid="stSliderThumbValue"]) > div:first-child {
    background: rgba(255, 255, 255, 0.55) !important;
}
[data-testid="stSidebar"] [data-testid="stSlider"] div:has(> [data-testid="stSliderThumbValue"]) {
    background-color: #FFFFFF !important;
    border: 2px solid #0F3D5E !important;
    box-shadow: 0 0 6px rgba(255, 255, 255, 0.9) !important;
}
[data-testid="stSidebar"] hr {
    border-color: rgba(255, 255, 255, 0.20) !important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
    border-radius: 8px;
    transition: background-color 0.15s ease;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
    background-color: rgba(255, 255, 255, 0.12) !important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"] {
    background-color: rgba(255, 255, 255, 0.22) !important;
    font-weight: 600;
}
[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"],
[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"],
[data-testid="stSidebar"] .stDateInput input,
[data-testid="stSidebar"] .stDateInput div[data-baseweb="input"] {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
}
[data-testid="stSidebar"] .stSelectbox div[data-baseweb="select"] span,
[data-testid="stSidebar"] .stMultiSelect div[data-baseweb="select"] span,
[data-testid="stSidebar"] .stDateInput input {
    color: #0F172A !important;
}
/* Seluruh tombol & segmented control di sidebar: kontras tegas (terang = teks gelap, aktif = teal + teks putih) */
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"],
[data-testid="stSidebar"] button[kind="secondary"] {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    opacity: 1 !important;
}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] *,
[data-testid="stSidebar"] button[kind="secondary"] * {
    color: #0F172A !important;
    fill: #0F172A !important;
    opacity: 1 !important;
}
/* Base rule seluruh tombol segmented control di sidebar: latar terang #FFFFFF, teks gelap #0F172A */
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button,
[data-testid="stSidebar"] [data-baseweb="button-group"] button,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_control"],
[data-testid="stSidebar"] button[kind="segmented_control"] {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border-color: #CBD5E1 !important;
    opacity: 1 !important;
}
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button span,
[data-testid="stSidebar"] [data-baseweb="button-group"] button [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button span,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_control"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_control"] p,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_control"] span,
[data-testid="stSidebar"] button[kind="segmented_control"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] button[kind="segmented_control"] p,
[data-testid="stSidebar"] button[kind="segmented_control"] span {
    color: #0F172A !important;
    fill: #0F172A !important;
    opacity: 1 !important;
}
/* Status aktif segmented control di sidebar: latar teal tegas #0F766E, teks putih #FFFFFF */
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-pressed="true"],
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"],
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-pressed="true"],
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-checked="true"],
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_controlActive"],
[data-testid="stSidebar"] button[kind="segmented_controlActive"] {
    background-color: #0F766E !important;
    color: #FFFFFF !important;
    border: 1.5px solid #5EEAD4 !important;
    font-weight: 700 !important;
    opacity: 1 !important;
}
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-pressed="true"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-pressed="true"] p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-pressed="true"] span,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"] p,
[data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"] span,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-pressed="true"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-pressed="true"] p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-pressed="true"] span,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-checked="true"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-checked="true"] p,
[data-testid="stSidebar"] [data-baseweb="button-group"] button[aria-checked="true"] span,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_controlActive"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_controlActive"] p,
[data-testid="stSidebar"] [data-testid="stBaseButton-segmented_controlActive"] span,
[data-testid="stSidebar"] button[kind="segmented_controlActive"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] button[kind="segmented_controlActive"] p,
[data-testid="stSidebar"] button[kind="segmented_controlActive"] span {
    color: #FFFFFF !important;
    fill: #FFFFFF !important;
    opacity: 1 !important;
}

/* Panel berborder putih bersih di atas kanvas #EEF3F7 */
[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #FFFFFF;
    border-color: #D5E0EA !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 4px rgba(15, 23, 42, 0.05);
}

/* Kartu KPI: ringkas untuk kartu tanpa sparkline, sejajar 196px bila satu baris memiliki sparkline */
[data-testid="stMetric"] {
    background-color: #FFFFFF;
    border: 1px solid #D5E0EA;
    border-top: 3px solid #0F766E;
    border-radius: 12px;
    padding: 0.72rem 1rem !important;
    min-height: 118px !important;
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
}
[data-testid="stHorizontalBlock"]:has([data-testid="stMetric"] svg, [data-testid="stMetric"] canvas, [data-testid="stMetric"] [data-testid="stVegaLiteChart"]) [data-testid="stMetric"] {
    min-height: 196px !important;
}
[data-testid="stMetricLabel"] p {
    font-size: 0.84rem !important;
    font-weight: 600 !important;
    color: #334155 !important;
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: unset !important;
}
[data-testid="stMetricValue"] {
    font-size: 1.52rem !important;
    font-weight: 700 !important;
    color: #0F172A !important;
    line-height: 1.2 !important;
}
[data-testid="stMetricDelta"] {
    font-size: 0.78rem !important;
    white-space: normal !important;
}

/* Hero Banner Pacifica Ocean */
.pacifica-hero {
    background: linear-gradient(125deg, #0F3D5E 0%, #0F766E 100%);
    border-radius: 14px;
    padding: 1.25rem 1.5rem;
    margin-bottom: 1.1rem;
    color: #FFFFFF;
    box-shadow: 0 4px 12px rgba(15, 61, 94, 0.14);
}
.pacifica-hero h1 {
    font-size: 1.55rem;
    font-weight: 700;
    margin: 0 0 0.35rem 0;
    color: #FFFFFF;
    letter-spacing: -0.01em;
}
.pacifica-hero p {
    margin: 0;
    color: #E2E8F0;
    font-size: 0.93rem;
    line-height: 1.45;
}
.badge-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.75rem;
}
.badge-adapt {
    background-color: rgba(255, 255, 255, 0.16);
    color: #F0F9FF;
    border: 1px solid rgba(255, 255, 255, 0.32);
    padding: 0.22rem 0.7rem;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
}
.badge-synth {
    background-color: #FEF3C7;
    color: #92400E;
    border: 1px solid #FDE68A;
    padding: 0.22rem 0.7rem;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
}
.badge-rbac {
    background-color: #DCFCE7;
    color: #166534;
    border: 1px solid #86EFAC;
    padding: 0.22rem 0.7rem;
    border-radius: 999px;
    font-size: 0.77rem;
    font-weight: 600;
}

/* Banner Disclaimer Data Iklan Sintetis */
.synth-disclaimer {
    background-color: #FFFBEB;
    border: 1px solid #F59E0B;
    border-left: 5px solid #D97706;
    border-radius: 10px;
    padding: 0.9rem 1.15rem;
    margin-bottom: 1rem;
    color: #78350F;
    font-size: 0.9rem;
    line-height: 1.5;
}

/* Sub-kartu berwarna pastel lembut untuk Kotak Insight 4-Tahap */
.insight-card {
    border-radius: 10px;
    padding: 0.9rem 1rem;
    height: 100%;
    min-height: 155px;
    font-size: 0.88rem;
    line-height: 1.5;
    color: #1E293B;
}
.insight-card-1 { background-color: #F0FDFA; border: 1px solid #99F6E4; border-left: 4px solid #0F766E; }
.insight-card-2 { background-color: #EFF6FF; border: 1px solid #BFDBFE; border-left: 4px solid #1E40AF; }
.insight-card-3 { background-color: #FFFBEB; border: 1px solid #FDE68A; border-left: 4px solid #D97706; }
.insight-card-4 { background-color: #ECFDF5; border: 1px solid #A7F3D0; border-left: 4px solid #059669; }
.insight-step-title {
    font-size: 0.79rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 0.4rem;
}

/* Kartu tint lembut untuk pemisahan segmen Sales only vs Ads only */
.scope-card-sales {
    background-color: #F0F9FF;
    border: 1px solid #BAE6FD;
    border-left: 4px solid #0284C7;
    border-radius: 10px;
    padding: 0.8rem 1rem;
    margin-bottom: 0.6rem;
    font-size: 0.89rem;
    color: #0C4A6E;
}
.scope-card-ads {
    background-color: #FFFBEB;
    border: 1px solid #FDE68A;
    border-left: 4px solid #D97706;
    border-radius: 10px;
    padding: 0.8rem 1rem;
    margin-bottom: 0.6rem;
    font-size: 0.89rem;
    color: #78350F;
}

/* Penanda merk di sidebar */
.sidebar-brand {
    background: linear-gradient(125deg, #0F3D5E 0%, #0F766E 100%);
    color: #FFFFFF;
    border-radius: 10px;
    padding: 0.75rem 0.9rem;
    margin-bottom: 0.8rem;
}
.sidebar-brand-title {
    font-size: 0.98rem;
    font-weight: 700;
    margin: 0;
}
.sidebar-brand-sub {
    font-size: 0.75rem;
    color: #CCFBF1;
    margin: 0.15rem 0 0 0;
}
</style>
""",
        unsafe_allow_html=True,
    )


def render_sidebar_navigation() -> None:
    """Menu navigasi sidebar rapi dengan ikon Material (judul brand di sebelah panah tutup sidebar)."""
    from streamlit.errors import StreamlitPageNotFoundError

    st.sidebar.markdown("##### :material/explore: Navigasi Halaman")
    nav_items = [
        ("app.py", "Ringkasan Eksekutif", ":material/dashboard:"),
        ("pages/1_Sales_Performance.py", "1. Kinerja Penjualan", ":material/trending_up:"),
        ("pages/2_Holiday_Sales.py", "2. Hari Libur & Akhir Pekan", ":material/event_available:"),
        ("pages/3_Cross_Channel_Segment.py", "3. Segmen Lintas Kanal", ":material/hub:"),
    ]
    for target, label, icon in nav_items:
        try:
            st.sidebar.page_link(target, label=label, icon=icon)
        except StreamlitPageNotFoundError:
            # Terjadi hanya saat halaman di pages/ dijalankan terisolasi lewat AppTest.from_file
            continue
    st.sidebar.divider()


def render_page_header(title: str, subtitle: str, show_ads_badge: bool = True) -> None:
    """Merender hero header halaman seragam tanpa baris kosong HTML agar aman dari bug Markdown."""
    badges = [
        '<span class="badge-adapt">LOKASI ADAPTASI: Golden Bay Galleria, California (USD Simulasi)</span>',
    ]
    if show_ads_badge:
        badges.append(
            '<span class="badge-synth">DATA IKLAN: SINTETIS / SIMULASI (Asosiasi Segmen)</span>'
        )
    badges.append('<span class="badge-rbac">AKSES DATA: schema mart (role_bi_viewer)</span>')

    badges_html = "".join(badges)
    html_block = (
        '<div class="pacifica-hero">'
        f"<h1>{title}</h1>"
        f"<p>{subtitle}</p>"
        f'<div class="badge-row">{badges_html}</div>'
        "</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_synthetic_ads_disclaimer() -> None:
    """Banner disclaimer tegas khusus analisis iklan sintetis & lintas kanal."""
    html_block = (
        '<div class="synth-disclaimer">'
        "<strong>Peringatan Transparansi &amp; Metodologi Lintas Kanal:</strong><br>"
        "1. Seluruh metrik pemasaran/iklan digital (<code>10,000</code> pengguna) bersifat "
        "<strong>SINTETIS / SIMULASI</strong>, sedangkan lokasi mal (<code>Golden Bay Galleria</code>) "
        "adalah hasil <strong>ADAPTASI</strong>.<br>"
        "2. Tidak terdapat ID pelanggan bersama antara transaksi kasir dan iklan "
        "(<code>customer_id != user_id</code>). Perbandingan di bawah ini murni bersifat "
        "<strong>ASOSIASI pada tingkat segmen demografi</strong>, bukan atribusi maupun hubungan sebab-akibat."
        "</div>"
    )
    st.markdown(html_block, unsafe_allow_html=True)


def render_currency_sidebar() -> tuple[str, int]:
    """Kontrol konversi mata uang UI-only (USD asli vs simulasi tampilan IDR) di sidebar."""
    if "ui_currency" not in st.session_state:
        st.session_state["ui_currency"] = "USD ($)"
    if "ui_idr_rate" not in st.session_state:
        st.session_state["ui_idr_rate"] = DEFAULT_IDR_RATE

    st.sidebar.markdown("##### :material/currency_exchange: Tampilan Mata Uang")
    currency_choice = st.sidebar.segmented_control(
        "Pilih Mata Uang (UI)",
        options=["USD ($)", "IDR (Rp)"],
        key="ui_currency",
        help="Nilai asli di Data Mart disimpan dalam USD (simulasi). Konversi IDR hanya dilakukan pada tampilan UI.",
    )
    if not currency_choice:
        currency_choice = "USD ($)"

    idr_rate = int(st.session_state.get("ui_idr_rate", DEFAULT_IDR_RATE))
    if currency_choice == "IDR (Rp)":
        idr_rate = st.sidebar.slider(
            "Kurs Simulasi (IDR per 1 USD)",
            min_value=14_000,
            max_value=18_500,
            step=100,
            key="ui_idr_rate",
        )
        st.sidebar.caption(f"Simulasi UI: `1 USD = Rp {idr_rate:,}` (data DB tetap USD).")

    currency_code = "IDR" if currency_choice == "IDR (Rp)" else "USD"
    return currency_code, idr_rate


def render_time_period_sidebar(
    min_dt: date,
    max_dt: date,
    prefix: str,
) -> tuple[date, date]:
    """Kontrol Periode Waktu terpadu (Semua / 2021 / 2022 / 2023 / Kustom) di sidebar."""
    mode_key = f"{prefix}_period_mode"
    custom_key = f"{prefix}_custom_dates"

    if mode_key not in st.session_state:
        st.session_state[mode_key] = "Semua"
    if custom_key not in st.session_state:
        st.session_state[custom_key] = (min_dt, max_dt)

    period_mode = st.sidebar.segmented_control(
        "Periode Waktu",
        options=["Semua", "2021", "2022", "2023", "Kustom"],
        key=mode_key,
    ) or "Semua"

    preset_ranges = {
        "Semua": (min_dt, max_dt),
        "2021": (date(2021, 1, 1), date(2021, 12, 31)),
        "2022": (date(2022, 1, 1), date(2022, 12, 31)),
        "2023": (date(2023, 1, 1), max_dt),
    }

    if period_mode in preset_ranges:
        start_dt, end_dt = preset_ranges[period_mode]
        st.sidebar.caption(f"Aktif: `{start_dt.isoformat()}` s.d. `{end_dt.isoformat()}`")
        return start_dt, end_dt

    date_input_val = st.sidebar.date_input(
        "Rentang Tanggal Kustom",
        min_value=min_dt,
        max_value=max_dt,
        key=custom_key,
    )
    if isinstance(date_input_val, (tuple, list)):
        start_dt = date_input_val[0] if len(date_input_val) >= 1 else min_dt
        end_dt = date_input_val[1] if len(date_input_val) >= 2 else start_dt
    else:
        start_dt = end_dt = date_input_val
    return start_dt, end_dt


def render_reset_filters_button(defaults: dict[str, Any], button_key: str = "btn_reset_filters") -> None:
    """Tombol Reset Filter 1-klik di sidebar dengan ikon Material."""
    def _on_reset() -> None:
        for k, v in defaults.items():
            st.session_state[k] = v

    st.sidebar.button(
        "Reset Semua Filter",
        key=button_key,
        icon=":material/restart_alt:",
        on_click=_on_reset,
        width="stretch",
        help="Kembalikan seluruh filter halaman ini dan tampilan mata uang ke pengaturan awal.",
    )


def convert_currency_value(amount_usd: float, currency: str = "USD", idr_rate: int = DEFAULT_IDR_RATE) -> float:
    """Mengonversi angka USD ke mata uang pilihan hanya untuk lapisan UI."""
    if currency == "IDR":
        return float(amount_usd) * float(idr_rate)
    return float(amount_usd)


def format_currency(
    amount_usd: float,
    currency: str = "USD",
    idr_rate: int = DEFAULT_IDR_RATE,
    compact: bool = False,
) -> str:
    """Memformat nilai uang USD atau hasil konversi UI IDR secara konsisten."""
    val = convert_currency_value(amount_usd, currency=currency, idr_rate=idr_rate)
    if currency == "IDR":
        if compact:
            if abs(val) >= 1_000_000_000_000:
                return f"Rp {val / 1_000_000_000_000:,.2f} T"
            if abs(val) >= 1_000_000_000:
                return f"Rp {val / 1_000_000_000:,.2f} M"
            if abs(val) >= 1_000_000:
                return f"Rp {val / 1_000_000:,.1f} Jt"
        return f"Rp {val:,.0f}"

    if compact:
        if abs(val) >= 1_000_000:
            return f"${val / 1_000_000:,.2f}M"
        if abs(val) >= 1_000:
            return f"${val / 1_000:,.1f}K"
    return f"${val:,.2f}"


def format_int(val: int | float) -> str:
    return f"{int(round(val)):,}"


def apply_plotly_theme(
    fig: go.Figure,
    height: int = 380,
    yaxis_title: str | None = None,
    xaxis_title: str | None = None,
    show_legend: bool = True,
    margin: dict[str, int] | None = None,
) -> go.Figure:
    """Menerapkan gaya visual Plotly Light Mode bersih (judul diletakkan di luar canvas agar tidak tertimpa modebar)."""
    layout_kwargs: dict[str, Any] = {
        "template": "plotly_white",
        "height": height,
        "margin": margin or dict(l=16, r=24, t=18, b=28),
        "paper_bgcolor": "#FFFFFF",
        "plot_bgcolor": "#FFFFFF",
        "font": dict(family="sans-serif", color="#0F172A", size=12),
        "hoverlabel": dict(bgcolor="#0F172A", font_size=12, font_color="#F8FAFC"),
        "showlegend": show_legend,
        "legend": dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        "transition": {"duration": 350, "easing": "cubic-in-out"},
    }
    if yaxis_title is not None:
        layout_kwargs["yaxis_title"] = yaxis_title
    if xaxis_title is not None:
        layout_kwargs["xaxis_title"] = xaxis_title

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(showgrid=False, linecolor="#CBD5E1")
    fig.update_yaxes(gridcolor="#E2E8F0", zerolinecolor="#CBD5E1")
    return fig


def _md_inline_to_html(text: str) -> str:
    """Mengonversi sintaks inline **bold** dan `code` menjadi HTML aman untuk kartu insight."""
    html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    html = re.sub(r"`([^`]+)`", r"<code>\1</code>", html)
    return html


def render_insight_box(
    section_title: str,
    what_happened: str,
    why_it_happened: str,
    impact: str,
    recommendation: str,
) -> None:
    """Merender kotak narasi insight 4-tahap dalam 4 kartu pastel semantik dengan ikon Material."""
    with st.container(border=True):
        st.markdown(f"#### :material/lightbulb: Ringkasan Insight: {section_title}")
        c1, c2, c3, c4 = st.columns(4, gap="small")
        steps = [
            (c1, "insight-card-1", ":material/insights: 1. Apa yang Terjadi", what_happened),
            (c2, "insight-card-2", ":material/psychology: 2. Mengapa", why_it_happened),
            (c3, "insight-card-3", ":material/analytics: 3. Dampak", impact),
            (c4, "insight-card-4", ":material/task_alt: 4. Rekomendasi", recommendation),
        ]
        for col, css_cls, label, body in steps:
            with col:
                st.markdown(f"**{label}**")
                st.markdown(
                    f'<div class="insight-card {css_cls}">{_md_inline_to_html(body)}</div>',
                    unsafe_allow_html=True,
                )


def render_csv_download(
    df: pd.DataFrame,
    filename: str,
    label: str = "Unduh Tabel Ringkasan (CSV)",
    key: str | None = None,
) -> None:
    """Tombol ekspor CSV UTF-8 dengan ikon Material."""
    csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label=label,
        data=csv_bytes,
        file_name=filename,
        mime="text/csv",
        icon=":material/download:",
        key=key,
    )
