"""Halaman 2: Analisis Hari Libur, Akhir Pekan (Rata-rata per Hari), & Simulator What-If."""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import components as ui  # noqa: E402
import queries as db  # noqa: E402

st.set_page_config(
    page_title="Hari Libur & Akhir Pekan — Pacifica Retail BI",
    page_icon=":material/event_available:",
    layout="wide",
    initial_sidebar_state="expanded",
)

ui.inject_custom_css()
ui.render_sidebar_navigation()

opts = db.fetch_filter_options()
min_dt: date = opts["min_date"]
max_dt: date = opts["max_date"]

HOLIDAY_DEFAULTS = {
    "ui_currency": "USD ($)",
    "ui_idr_rate": ui.DEFAULT_IDR_RATE,
    "hs_date_range": (min_dt, max_dt),
    "hs_years": [],
    "hs_categories": [],
    "hs_statuses": [],
    "hs_day_cats": [],
    "hs_whatif_hol_pct": 15,
    "hs_whatif_wknd_pct": 5,
}
for k, v in HOLIDAY_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

currency, idr_rate = ui.render_currency_sidebar()

st.sidebar.divider()
st.sidebar.markdown("##### :material/filter_alt: Filter Kalender & Kategori")
ui.render_reset_filters_button(HOLIDAY_DEFAULTS, button_key="reset_holiday_page")

date_input_val = st.sidebar.date_input(
    "Rentang Tanggal Kalender",
    min_value=min_dt,
    max_value=max_dt,
    key="hs_date_range",
)
if isinstance(date_input_val, (tuple, list)):
    start_dt = date_input_val[0] if len(date_input_val) >= 1 else min_dt
    end_dt = date_input_val[1] if len(date_input_val) >= 2 else start_dt
else:
    start_dt = end_dt = date_input_val

sel_years = tuple(
    st.sidebar.multiselect(
        "Tahun (kosong = semua)",
        options=opts["years"],
        key="hs_years",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_cats = tuple(
    st.sidebar.multiselect(
        "Kategori Produk (kosong = semua)",
        options=opts["categories"],
        key="hs_categories",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_statuses = tuple(
    st.sidebar.multiselect(
        "Status Hari Libur",
        options=opts["holiday_statuses"],
        key="hs_statuses",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_day_cats = tuple(
    st.sidebar.multiselect(
        "Tipe Hari (Weekday / Weekend)",
        options=opts["day_categories"],
        key="hs_day_cats",
        placeholder="Semua (pilih untuk filter)",
    )
)

st.sidebar.caption(
    "Catatan Grain Data: Halaman ini membaca ringkasan harian *zero-filled* (`6.376` baris: "
    "tanggal × kategori × tipe hari) sehingga filter demografi/pembayaran tidak diterapkan di sini."
)

ui.render_page_header(
    title="2. Analisis Hari Libur, Akhir Pekan & Simulator What-If",
    subtitle=(
        "Perbandingan adil rata-rata penjualan dan faktur PER HARI (bukan total mentah) antar status hari libur "
        "AS/California dan hari kerja vs akhir pekan di atas kalender kontinu 797 hari."
    ),
    show_ads_badge=False,
)

by_status_df, by_matrix_df = db.fetch_holiday_status_summary(
    start_date=start_dt,
    end_date=end_dt,
    years=sel_years,
    categories=sel_cats,
    holiday_statuses=sel_statuses,
    day_categories=sel_day_cats,
)
named_df, cat_hol_df, zero_rows_df = db.fetch_named_holidays_and_categories(
    start_date=start_dt,
    end_date=end_dt,
    years=sel_years,
    categories=sel_cats,
    holiday_statuses=sel_statuses,
    day_categories=sel_day_cats,
)

if by_status_df.empty:
    st.warning(
        "Tidak ada data harian untuk kombinasi filter tersebut. "
        "Klik **Reset Semua Filter** di sidebar."
    )
    st.stop()

total_days = int(by_status_df["calendar_days"].sum())
total_rev = float(by_status_df["total_revenue"].sum())
total_inv = int(by_status_df["total_invoices"].sum())
overall_daily_rev = total_rev / max(total_days, 1)
overall_daily_inv = total_inv / max(total_days, 1)

non_hol_rows = by_status_df[by_status_df["holiday_status"] == "Non-Holiday"]
hol_only_rows = by_status_df[by_status_df["holiday_status"] != "Non-Holiday"]

non_hol_avg = (
    float(non_hol_rows["total_revenue"].sum()) / max(int(non_hol_rows["calendar_days"].sum()), 1)
    if not non_hol_rows.empty
    else overall_daily_rev
)
hol_days_cnt = int(hol_only_rows["calendar_days"].sum()) if not hol_only_rows.empty else 0
hol_avg = (
    float(hol_only_rows["total_revenue"].sum()) / max(hol_days_cnt, 1)
    if hol_days_cnt > 0
    else 0.0
)
hol_diff_pct = (100.0 * (hol_avg - non_hol_avg) / non_hol_avg) if (non_hol_avg > 0 and hol_days_cnt > 0) else 0.0

# 5 KPI Harian ditata lega (3 + 2) agar bebas ellipsis
r1c1, r1c2, r1c3 = st.columns(3, gap="medium")
with r1c1:
    st.metric(
        "Hari Kalender Terfilter",
        f"{total_days:,} Hari",
        delta=f"{hol_days_cnt} hari libur / observance",
        delta_color="off",
        delta_arrow="off",
        icon=":material/calendar_month:",
        border=True,
    )
with r1c2:
    st.metric(
        "Rata-rata Omzet / Hari",
        ui.format_currency(overall_daily_rev, currency, idr_rate),
        delta=f"Total: {ui.format_currency(total_rev, currency, idr_rate, compact=True)}",
        delta_color="off",
        delta_arrow="off",
        icon=":material/payments:",
        border=True,
    )
with r1c3:
    st.metric(
        "Rata-rata Faktur / Hari",
        f"{overall_daily_inv:,.1f}",
        delta=f"Total: {total_inv:,} faktur",
        delta_color="off",
        delta_arrow="off",
        icon=":material/receipt_long:",
        border=True,
    )

r2c1, r2c2 = st.columns(2, gap="medium")
with r2c1:
    st.metric(
        "Rata-rata Omzet Hari Libur / Hari",
        ui.format_currency(hol_avg, currency, idr_rate) if hol_days_cnt > 0 else "N/A",
        delta=f"{hol_diff_pct:+.2f}% vs Non-Holiday" if hol_days_cnt > 0 else "Filter tanpa hari libur",
        delta_color="normal" if hol_days_cnt > 0 else "off",
        delta_arrow="auto" if hol_days_cnt > 0 else "off",
        icon=":material/celebration:",
        border=True,
    )
with r2c2:
    st.metric(
        "Hari/Kategori Tanpa Transaksi",
        f"{len(zero_rows_df)} Baris",
        delta="Tetap dihitung untuk akurasi rata-rata",
        delta_color="off",
        delta_arrow="off",
        icon=":material/grid_view:",
        border=True,
        help="Tabel fakta harian menggunakan pola zero-filled dense table (797 tanggal × 8 kategori = 6,376 baris); kombinasi tanpa transaksi tetap disimpan bernilai 0 agar penyebut rata-rata harian akurat.",
    )

# Visual 1: Rata-rata Penjualan & Faktur per Hari (judul di luar canvas Plotly)
col_left, col_right = st.columns(2, gap="large")

with col_left:
    with st.container(border=True):
        st.markdown("##### :material/bar_chart: Rata-rata Omzet/Hari menurut Status Libur")
        status_plot = by_status_df.copy()
        status_plot["display_avg_rev"] = status_plot["avg_revenue_per_day"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )
        fig_status = go.Figure()
        fig_status.add_trace(
            go.Bar(
                x=status_plot["holiday_status"],
                y=status_plot["display_avg_rev"],
                name=f"Rata-rata Omzet/Hari ({currency})",
                marker_color=[
                    ui.PALETTE["teal"] if s == "Non-Holiday" else ui.PALETTE["navy"]
                    for s in status_plot["holiday_status"]
                ],
                text=[
                    ui.format_currency(v, currency, idr_rate, compact=True)
                    for v in status_plot["avg_revenue_per_day"]
                ],
                textposition="outside",
                cliponaxis=False,
                customdata=status_plot[["calendar_days", "avg_invoices_per_day", "total_invoices"]],
                hovertemplate=(
                    "<b>%{x}</b> (%{customdata[0]} hari kalender)<br>"
                    f"Rata-rata Omzet/Hari: {currency} %{{y:,.2f}}<br>"
                    "Rata-rata Faktur/Hari: %{customdata[1]:.2f} (Total: %{customdata[2]:,})<extra></extra>"
                ),
            )
        )
        max_y = float(status_plot["display_avg_rev"].max()) if not status_plot.empty else 1.0
        fig_status.update_yaxes(range=[0, max_y * 1.24])
        ui.apply_plotly_theme(
            fig_status,
            height=360,
            yaxis_title=f"Rata-rata Omzet / Hari ({currency})",
            show_legend=False,
        )
        st.plotly_chart(fig_status, width="stretch")

with col_right:
    with st.container(border=True):
        st.markdown("##### :material/weekend: Perbandingan Weekday vs Weekend (Omzet/Hari)")
        mat_plot = by_matrix_df.copy()
        mat_plot["display_avg_rev"] = mat_plot["avg_revenue_per_day"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )
        mat_plot["label_text"] = mat_plot["avg_revenue_per_day"].apply(
            lambda v: ui.format_currency(v, currency, idr_rate, compact=True)
        )
        fig_mat = px.bar(
            mat_plot,
            x="holiday_status",
            y="display_avg_rev",
            color="day_category",
            barmode="group",
            text="label_text",
            color_discrete_map={"Weekday": ui.PALETTE["navy"], "Weekend": ui.PALETTE["amber"]},
            hover_data={
                "calendar_days": True,
                "avg_invoices_per_day": True,
                "display_avg_rev": ":,.2f",
                "label_text": False,
            },
            labels={
                "holiday_status": "Status Hari Libur",
                "display_avg_rev": f"Rata-rata Omzet / Hari ({currency})",
                "day_category": "Tipe Hari",
                "calendar_days": "Jumlah Hari",
                "avg_invoices_per_day": "Rata-rata Faktur/Hari",
            },
        )
        fig_mat.update_traces(
            textposition="outside",
            textangle=0,
            cliponaxis=False,
        )
        max_mat_y = float(mat_plot["display_avg_rev"].max()) if not mat_plot.empty else 1.0
        fig_mat.update_yaxes(range=[0, max_mat_y * 1.24])
        ui.apply_plotly_theme(fig_mat, height=360)
        st.plotly_chart(fig_mat, width="stretch")

# Visual 2: Tab Hari Libur Bernama, Kategori, & Zero-Filled
tab_named, tab_cat_hol, tab_zeros = st.tabs(
    [
        ":material/event: Peringkat Hari Libur Spesifik",
        ":material/category: Rincian Kategori pada Hari Libur",
        f":material/grid_on: Baris Zero-Filled ({len(zero_rows_df)} Baris)",
    ]
)

with tab_named:
    with st.container(border=True):
        st.markdown("##### :material/flag: Rata-rata Omzet Harian per Hari Libur vs Baseline Non-Holiday")
        if named_df.empty:
            st.info("Tidak ada tanggal hari libur bernama pada filter yang dipilih.")
        else:
            np_df = named_df.sort_values("avg_revenue_per_day", ascending=True).copy()
            np_df["display_avg_rev"] = np_df["avg_revenue_per_day"].apply(
                lambda v: ui.convert_currency_value(v, currency, idr_rate)
            )
            fig_named = px.bar(
                np_df,
                x="display_avg_rev",
                y="holiday_name",
                color="holiday_status",
                orientation="h",
                color_discrete_map={
                    "National Holiday": ui.PALETTE["navy"],
                    "California Holiday": ui.PALETTE["teal"],
                    "Observance": ui.PALETTE["amber"],
                },
                hover_data={"occurrences": True, "avg_invoices_per_day": True},
                labels={
                    "display_avg_rev": f"Rata-rata Omzet / Hari ({currency})",
                    "holiday_name": "Nama Hari Libur",
                    "holiday_status": "Status",
                    "occurrences": "Kemunculan (Hari)",
                    "avg_invoices_per_day": "Rata-rata Faktur/Hari",
                },
            )
            baseline_disp = ui.convert_currency_value(non_hol_avg, currency, idr_rate)
            fig_named.add_vline(
                x=baseline_disp,
                line_dash="dash",
                line_color=ui.PALETTE["coral"],
                annotation_text="Baseline Non-Holiday",
                annotation_position="top right",
            )
            ui.apply_plotly_theme(fig_named, height=410)
            st.plotly_chart(fig_named, width="stretch")

with tab_cat_hol:
    with st.container(border=True):
        st.markdown("##### :material/inventory_2: Rata-rata Omzet Harian per Kategori menurut Status Libur")
        ch_plot = cat_hol_df.copy()
        ch_plot["display_avg_rev"] = ch_plot["avg_revenue_per_day"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )
        fig_ch = px.bar(
            ch_plot,
            x="category_name",
            y="display_avg_rev",
            color="holiday_status",
            barmode="group",
            color_discrete_sequence=ui.CATEGORY_COLOR_SEQUENCE,
            labels={
                "category_name": "Kategori Produk",
                "display_avg_rev": f"Rata-rata Omzet / Hari ({currency})",
                "holiday_status": "Status Hari Libur",
            },
        )
        ui.apply_plotly_theme(fig_ch, height=390)
        st.plotly_chart(fig_ch, width="stretch")

with tab_zeros:
    with st.container(border=True):
        st.markdown(
            "Baris di bawah ini adalah kombinasi **tanggal × kategori** tanpa transaksi yang diisi `0` "
            "pada Data Warehouse agar pembagi jumlah hari setiap kategori tetap konsisten (`797` hari)."
        )
        if zero_rows_df.empty:
            st.info("Tidak ada baris bernilai 0 pada kombinasi filter saat ini.")
        else:
            st.dataframe(
                zero_rows_df,
                width="stretch",
                hide_index=True,
                column_config={
                    "full_date": "Tanggal",
                    "day_name": "Hari",
                    "holiday_status": "Status Libur",
                    "day_category": "Tipe Hari",
                    "category_name": "Kategori",
                    "total_invoices": "Faktur",
                    "total_quantity": "Unit",
                    "total_sales_amount": st.column_config.NumberColumn("Omzet (USD)", format="$%.2f"),
                },
            )

st.divider()


# Bagian 3: Mini What-If Simulator berbasis st.slider di dalam @st.fragment
@st.fragment
def render_holiday_what_if_simulator(matrix_df: pd.DataFrame) -> None:
    with st.container(border=True):
        st.markdown("### :material/tune: Mini What-If Simulator: Promo Hari Libur & Akhir Pekan")
        st.caption(
            "Geser slider di bawah untuk menyimulasikan estimasi tambahan omzet apabila program promosi musiman "
            "berhasil meningkatkan rata-rata penjualan harian pada **Hari Libur** dan **Akhir Pekan Non-Libur**."
        )

        s_col1, s_col2 = st.columns(2, gap="large")
        with s_col1:
            hol_uplift_pct = st.slider(
                "Target Kenaikan Rata-rata Omzet Hari Libur (%)",
                min_value=0,
                max_value=50,
                step=1,
                key="hs_whatif_hol_pct",
            )
        with s_col2:
            wknd_uplift_pct = st.slider(
                "Target Kenaikan Rata-rata Omzet Akhir Pekan Non-Libur (%)",
                min_value=0,
                max_value=30,
                step=1,
                key="hs_whatif_wknd_pct",
            )

        is_hol_mask = matrix_df["holiday_status"] != "Non-Holiday"
        is_nonhol_wknd_mask = (matrix_df["holiday_status"] == "Non-Holiday") & (
            matrix_df["day_category"] == "Weekend"
        )

        hol_base_rev = float(matrix_df.loc[is_hol_mask, "total_revenue"].sum())
        wknd_base_rev = float(matrix_df.loc[is_nonhol_wknd_mask, "total_revenue"].sum())
        other_base_rev = float(
            matrix_df.loc[~(is_hol_mask | is_nonhol_wknd_mask), "total_revenue"].sum()
        )

        added_hol_rev = hol_base_rev * (hol_uplift_pct / 100.0)
        added_wknd_rev = wknd_base_rev * (wknd_uplift_pct / 100.0)
        total_added_rev = added_hol_rev + added_wknd_rev
        base_total = hol_base_rev + wknd_base_rev + other_base_rev
        projected_total = base_total + total_added_rev
        total_lift_pct = 100.0 * total_added_rev / max(base_total, 1.0)

        m1, m2, m3 = st.columns(3, gap="medium")
        with m1:
            st.metric(
                "Estimasi Tambahan Omzet",
                ui.format_currency(total_added_rev, currency, idr_rate),
                delta=f"+{total_lift_pct:.2f}% dari baseline",
                delta_arrow="off",
                icon=":material/trending_up:",
                border=True,
            )
        with m2:
            st.metric(
                "Tambahan dari Hari Libur",
                ui.format_currency(added_hol_rev, currency, idr_rate),
                delta=f"+{hol_uplift_pct}% × {int(matrix_df.loc[is_hol_mask, 'calendar_days'].sum())} hari libur",
                delta_color="off",
                delta_arrow="off",
                icon=":material/celebration:",
                border=True,
            )
        with m3:
            st.metric(
                "Proyeksi Total Omzet Baru",
                ui.format_currency(projected_total, currency, idr_rate),
                delta=f"Baseline: {ui.format_currency(base_total, currency, idr_rate, compact=True)}",
                delta_color="off",
                delta_arrow="off",
                icon=":material/account_balance_wallet:",
                border=True,
            )

        sim_chart_df = pd.DataFrame(
            {
                "Segmen Kalender": [
                    "Hari Libur / Observance",
                    "Akhir Pekan Non-Libur",
                    "Hari Kerja Non-Libur",
                ],
                "Baseline Aktual": [
                    ui.convert_currency_value(hol_base_rev, currency, idr_rate),
                    ui.convert_currency_value(wknd_base_rev, currency, idr_rate),
                    ui.convert_currency_value(other_base_rev, currency, idr_rate),
                ],
                "Tambahan What-If": [
                    ui.convert_currency_value(added_hol_rev, currency, idr_rate),
                    ui.convert_currency_value(added_wknd_rev, currency, idr_rate),
                    0.0,
                ],
            }
        )
        fig_sim = go.Figure()
        fig_sim.add_trace(
            go.Bar(
                name="Baseline Aktual",
                x=sim_chart_df["Segmen Kalender"],
                y=sim_chart_df["Baseline Aktual"],
                marker_color=ui.PALETTE["navy"],
            )
        )
        fig_sim.add_trace(
            go.Bar(
                name="Estimasi Tambahan (What-If)",
                x=sim_chart_df["Segmen Kalender"],
                y=sim_chart_df["Tambahan What-If"],
                marker_color=ui.PALETTE["emerald"],
            )
        )
        fig_sim.update_layout(barmode="stack")
        ui.apply_plotly_theme(
            fig_sim,
            height=290,
            yaxis_title=f"Total Omzet ({currency})",
        )
        st.plotly_chart(fig_sim, width="stretch")


render_holiday_what_if_simulator(by_matrix_df)

st.divider()

ui.render_insight_box(
    section_title="Perbandingan Hari Libur & Akhir Pekan",
    what_happened=(
        f"Rata-rata omzet harian pada **Non-Holiday** mencapai "
        f"**{ui.format_currency(non_hol_avg, currency, idr_rate)}/hari**, sedangkan pada **Hari Libur/Observance** "
        f"tercatat **{ui.format_currency(hol_avg, currency, idr_rate)}/hari** "
        f"(**{hol_diff_pct:+.2f}%**). Laju transaksi harian relatif merata (~`{overall_daily_inv:.1f}` faktur/hari)."
    ),
    why_it_happened=(
        "Tidak terlihat lonjakan musiman tajam pada tanggal merah maupun akhir pekan karena pola transaksi ritel "
        "berjalan stabil sepanjang tahun tanpa dorongan kampanye diskon khusus hari besar nasional/California."
    ),
    impact=(
        f"Terdapat **{hol_days_cnt} hari libur/observance** yang belum dimanfaatkan sebagai puncak penjualan "
        "(missed seasonal uplift), sementara perbandingan memakai total mentah akan menyesatkan karena jumlah "
        "hari `Non-Holiday` jauh lebih banyak."
    ),
    recommendation=(
        "Luncurkan promo bertema hari libur (Holiday Flash Sale pada `Thanksgiving`, `Memorial Day`, dan "
        "`Presidents Day`) untuk mengangkat rata-rata penjualan harian hari libur melampaui baseline hari biasa."
    ),
)

with st.expander("Tabel Ringkasan Kinerja Harian (Status Libur × Tipe Hari) & Unduh CSV", icon=":material/table_chart:", expanded=True):
    export_mat = by_matrix_df.copy()
    export_mat["display_total_revenue"] = export_mat["total_revenue"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    export_mat["display_avg_revenue_per_day"] = export_mat["avg_revenue_per_day"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    st.dataframe(
        export_mat[
            [
                "holiday_status",
                "day_category",
                "calendar_days",
                "total_invoices",
                "avg_invoices_per_day",
                "display_total_revenue",
                "display_avg_revenue_per_day",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "holiday_status": "Status Libur",
            "day_category": "Tipe Hari",
            "calendar_days": st.column_config.NumberColumn("Hari", format="%d"),
            "total_invoices": st.column_config.NumberColumn("Total Faktur", format="%d"),
            "avg_invoices_per_day": st.column_config.NumberColumn("Faktur/Hari", format="%.2f"),
            "display_total_revenue": st.column_config.NumberColumn(f"Total Omzet ({currency})", format="%.2f"),
            "display_avg_revenue_per_day": st.column_config.NumberColumn(f"Omzet/Hari ({currency})", format="%.2f"),
        },
    )
    ui.render_csv_download(
        export_mat,
        filename="pacifica_ringkasan_hari_libur.csv",
        label="Unduh Ringkasan Hari Libur & Akhir Pekan (CSV)",
        key="dl_holiday_matrix_csv",
    )
