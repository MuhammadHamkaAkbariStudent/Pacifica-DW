"""Halaman 1: Analisis Kinerja Penjualan Ritel, Animasi Bulanan, & Drill-Down Kategori."""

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
    page_title="Kinerja Penjualan — Pacifica Retail BI",
    page_icon=":material/trending_up:",
    layout="wide",
    initial_sidebar_state="expanded",
)

ui.inject_custom_css()
ui.render_sidebar_navigation()

opts = db.fetch_filter_options()
min_dt: date = opts["min_date"]
max_dt: date = opts["max_date"]

SALES_DEFAULTS = {
    "ui_currency": "USD ($)",
    "ui_idr_rate": ui.DEFAULT_IDR_RATE,
    "sp_date_range": (min_dt, max_dt),
    "sp_years": [],
    "sp_categories": [],
    "sp_genders": [],
    "sp_age_groups": [],
    "sp_payments": [],
    "sp_granularity": "Bulanan",
    "sp_drill_cat": "Semua Kategori",
}
for k, v in SALES_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

currency, idr_rate = ui.render_currency_sidebar()

st.sidebar.divider()
st.sidebar.markdown("##### :material/filter_alt: Filter Penjualan Ritel")
ui.render_reset_filters_button(SALES_DEFAULTS, button_key="reset_sales_page")

date_input_val = st.sidebar.date_input(
    "Rentang Tanggal Transaksi",
    min_value=min_dt,
    max_value=max_dt,
    key="sp_date_range",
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
        key="sp_years",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_cats = tuple(
    st.sidebar.multiselect(
        "Kategori Produk (kosong = semua)",
        options=opts["categories"],
        key="sp_categories",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_genders = tuple(
    st.sidebar.multiselect(
        "Gender Pelanggan",
        options=opts["genders"],
        key="sp_genders",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_ages = tuple(
    st.sidebar.multiselect(
        "Kelompok Usia",
        options=opts["age_groups"],
        key="sp_age_groups",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_payments = tuple(
    st.sidebar.multiselect(
        "Metode Pembayaran",
        options=opts["payment_methods"],
        key="sp_payments",
        placeholder="Semua (pilih untuk filter)",
    )
)

ui.render_page_header(
    title="1. Kinerja Penjualan & Drill-Down Kategori",
    subtitle=(
        "Analisis tren omzet ritel multi-periode, dinamika 8 kategori produk, profil demografi pembeli, "
        "dan distribusi metode pembayaran di Golden Bay Galleria."
    ),
    show_ads_badge=False,
)

exec_kpis = db.fetch_executive_kpis()
filt_kpis = db.fetch_filtered_sales_kpis(
    start_date=start_dt,
    end_date=end_dt,
    years=sel_years,
    categories=sel_cats,
    genders=sel_genders,
    age_groups=sel_ages,
    payment_methods=sel_payments,
)

if filt_kpis["total_invoices"] == 0:
    st.warning(
        "Tidak ada transaksi yang cocok dengan kombinasi filter saat ini. "
        "Klik **Reset Semua Filter** di sidebar untuk mengembalikan tampilan awal."
    )
    st.stop()

rev_ratio = 100.0 * filt_kpis["total_revenue"] / max(exec_kpis["total_revenue"], 1.0)
inv_ratio = 100.0 * filt_kpis["total_invoices"] / max(exec_kpis["total_invoices"], 1)

units_per_inv = filt_kpis["total_units"] / max(filt_kpis["total_invoices"], 1)

# 5 KPI ditata lega dalam 2 baris (3 + 2) agar bebas ellipsis
r1c1, r1c2, r1c3 = st.columns(3, gap="medium")
with r1c1:
    st.metric(
        "Pendapatan Terfilter",
        ui.format_currency(filt_kpis["total_revenue"], currency, idr_rate),
        delta=f"{rev_ratio:.1f}% dari total Data Mart",
        delta_color="off",
        delta_arrow="off",
        icon=":material/payments:",
        border=True,
    )
with r1c2:
    st.metric(
        "Jumlah Faktur Transaksi",
        ui.format_int(filt_kpis["total_invoices"]),
        delta=f"{inv_ratio:.1f}% dari 99,457 faktur",
        delta_color="off",
        delta_arrow="off",
        icon=":material/receipt_long:",
        border=True,
    )
with r1c3:
    st.metric(
        "Total Unit Terjual",
        ui.format_int(filt_kpis["total_units"]),
        delta=f"~{units_per_inv:.2f} unit/faktur",
        delta_color="off",
        delta_arrow="off",
        icon=":material/inventory_2:",
        border=True,
    )

r2c1, r2c2 = st.columns(2, gap="medium")
with r2c1:
    st.metric(
        "Rata-rata Nilai Faktur (AOV)",
        ui.format_currency(filt_kpis["avg_order_value"], currency, idr_rate),
        delta="Nilai rata-rata per faktur",
        delta_color="off",
        delta_arrow="off",
        icon=":material/shopping_bag:",
        border=True,
    )
with r2c2:
    st.metric(
        "Rata-rata Omzet per Hari Aktif",
        ui.format_currency(filt_kpis["avg_daily_revenue"], currency, idr_rate),
        delta=f"Basis {filt_kpis['distinct_days']} hari aktif terfilter",
        delta_color="off",
        delta_arrow="off",
        icon=":material/calendar_today:",
        border=True,
    )

# Bagian 1: Tren Deret Waktu & Animasi Pergerakan Bulanan
tab_ts, tab_anim = st.tabs(
    [
        ":material/show_chart: Tren Deret Waktu & Range Slider",
        ":material/play_circle: Animasi Pergerakan Bulanan Kategori",
    ]
)

with tab_ts:
    with st.container(border=True):
        granularity = st.segmented_control(
            "Granularitas Waktu",
            options=["Bulanan", "Kuartalan", "Mingguan", "Harian"],
            key="sp_granularity",
        ) or "Bulanan"
        st.caption(
            "Tips Interaksi: Pilih granularitas waktu di atas, atau gunakan tombol **3B / 6B / 1T / Semua** "
            "dan geser **Range Slider** di bawah grafik untuk memperbesar periode tertentu."
        )

        ts_df = db.fetch_sales_timeseries(
            granularity=granularity,
            start_date=start_dt,
            end_date=end_dt,
            years=sel_years,
            categories=sel_cats,
            genders=sel_genders,
            age_groups=sel_ages,
            payment_methods=sel_payments,
        )
        ts_plot = ts_df.copy()
        ts_plot["display_revenue"] = ts_plot["total_revenue"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )

        st.markdown(f"##### :material/timeline: Tren Pendapatan Ritel ({granularity})")
        fig_ts = go.Figure()
        fig_ts.add_trace(
            go.Scatter(
                x=ts_plot["period_date"],
                y=ts_plot["display_revenue"],
                mode="lines+markers" if granularity != "Harian" else "lines",
                name=f"Pendapatan ({currency})",
                line=dict(color=ui.PALETTE["teal"], width=2.6 if granularity != "Harian" else 1.5),
                marker=dict(size=6, color=ui.PALETTE["navy"]),
                fill="tozeroy",
                fillcolor="rgba(15, 118, 110, 0.09)",
                customdata=ts_plot[["period_label", "total_invoices", "total_units"]],
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    f"Pendapatan: {currency} %{{y:,.2f}}<br>"
                    "Faktur: %{customdata[1]:,} | Unit: %{customdata[2]:,}<extra></extra>"
                ),
            )
        )
        ui.apply_plotly_theme(
            fig_ts,
            height=390,
            yaxis_title=f"Pendapatan ({currency})",
            show_legend=False,
        )
        fig_ts.update_xaxes(
            rangeslider_visible=True,
            rangeselector=dict(
                buttons=[
                    dict(count=3, label="3B", step="month", stepmode="backward"),
                    dict(count=6, label="6B", step="month", stepmode="backward"),
                    dict(count=1, label="1T", step="year", stepmode="backward"),
                    dict(step="all", label="Semua"),
                ]
            ),
        )
        st.plotly_chart(fig_ts, width="stretch")

with tab_anim:
    with st.container(border=True):
        st.markdown("##### :material/slideshow: Animasi Dinamika Pendapatan Bulanan per Kategori")
        anim_df = db.fetch_monthly_category_animation(
            start_date=start_dt,
            end_date=end_dt,
            years=sel_years,
            categories=sel_cats,
            genders=sel_genders,
            age_groups=sel_ages,
            payment_methods=sel_payments,
        )
        if anim_df.empty or anim_df["year_month"].nunique() < 2:
            st.info("Pilih rentang tanggal minimal 2 bulan untuk menjalankan animasi pergerakan kategori.")
        else:
            anim_plot = anim_df.copy()
            anim_plot["display_revenue"] = anim_plot["total_revenue"].apply(
                lambda v: ui.convert_currency_value(v, currency, idr_rate)
            )
            cat_order = (
                anim_plot.groupby("category_name")["display_revenue"]
                .sum()
                .sort_values(ascending=True)
                .index.tolist()
            )
            months_sorted = sorted(anim_plot["year_month"].unique().tolist())
            color_map = {
                cat: ui.CATEGORY_COLOR_SEQUENCE[idx % len(ui.CATEGORY_COLOR_SEQUENCE)]
                for idx, cat in enumerate(cat_order)
            }
            max_month_rev = float(anim_plot["display_revenue"].max()) * 1.22

            def _build_month_bar(month_str: str) -> go.Bar:
                sub = (
                    anim_plot[anim_plot["year_month"] == month_str]
                    .set_index("category_name")
                    .reindex(cat_order)
                    .fillna(0)
                )
                vals = sub["display_revenue"].tolist()
                return go.Bar(
                    x=vals,
                    y=cat_order,
                    orientation="h",
                    width=0.66,
                    marker=dict(color=[color_map[c] for c in cat_order]),
                    text=[
                        ui.format_currency(v_usd, currency, idr_rate, compact=True)
                        for v_usd in sub["total_revenue"].tolist()
                    ],
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate=(
                        f"<b>%{{y}}</b> ({month_str})<br>"
                        f"Pendapatan: {currency} %{{x:,.2f}}<extra></extra>"
                    ),
                )

            frames = [
                go.Frame(data=[_build_month_bar(m)], name=m)
                for m in months_sorted
            ]
            fig_anim = go.Figure(
                data=[_build_month_bar(months_sorted[0])],
                frames=frames,
            )
            fig_anim.update_layout(
                xaxis=dict(range=[0, max_month_rev], title=f"Pendapatan ({currency})"),
                yaxis=dict(categoryorder="array", categoryarray=cat_order, title=""),
                updatemenus=[
                    dict(
                        type="buttons",
                        direction="left",
                        x=0.0,
                        y=-0.16,
                        showactive=False,
                        buttons=[
                            dict(
                                label="Putar",
                                method="animate",
                                args=[
                                    None,
                                    {
                                        "frame": {"duration": 550, "redraw": True},
                                        "transition": {"duration": 250},
                                        "fromcurrent": True,
                                    },
                                ],
                            ),
                            dict(
                                label="Jeda",
                                method="animate",
                                args=[
                                    [None],
                                    {
                                        "frame": {"duration": 0, "redraw": False},
                                        "mode": "immediate",
                                    },
                                ],
                            ),
                        ],
                    )
                ],
                sliders=[
                    dict(
                        active=0,
                        x=0.14,
                        len=0.86,
                        y=-0.12,
                        currentvalue=dict(prefix="Bulan: ", font=dict(size=12)),
                        steps=[
                            dict(
                                method="animate",
                                label=m,
                                args=[
                                    [m],
                                    {
                                        "mode": "immediate",
                                        "frame": {"duration": 300, "redraw": True},
                                        "transition": {"duration": 200},
                                    },
                                ],
                            )
                            for m in months_sorted
                        ],
                    )
                ],
            )
            ui.apply_plotly_theme(
                fig_anim,
                height=470,
                show_legend=False,
                margin=dict(l=16, r=70, t=18, b=95),
            )
            st.plotly_chart(fig_anim, width="stretch")
            st.caption("Klik tombol Putar/Jeda atau geser slider bulan di bawah grafik untuk melihat dinamika bulanan.")

st.divider()

cat_summary_df = db.fetch_sales_by_category(
    start_date=start_dt,
    end_date=end_dt,
    years=sel_years,
    categories=sel_cats,
    genders=sel_genders,
    age_groups=sel_ages,
    payment_methods=sel_payments,
)


@st.fragment
def render_category_drilldown_fragment(cat_df_in: pd.DataFrame) -> None:
    st.markdown("### :material/ads_click: Peringkat Kategori & Drill-Down Interaktif")
    st.caption(
        "Klik langsung **batang kategori pada grafik** di kiri *atau* pilih **Pill Kategori** "
        "di bawah untuk membedah demografi, metode pembayaran, dan tren bulanan kategori tersebut."
    )

    avail_cats = cat_df_in["category_name"].tolist()
    pill_options = ["Semua Kategori"] + avail_cats
    if st.session_state.get("sp_drill_cat") not in pill_options:
        st.session_state["sp_drill_cat"] = "Semua Kategori"

    selected_pill = st.pills(
        "Fokus Drill-Down Kategori:",
        options=pill_options,
        key="sp_drill_cat",
    )
    active_cat = None if (not selected_pill or selected_pill == "Semua Kategori") else selected_pill

    left_col, right_col = st.columns([1.05, 1.35], gap="large")

    with left_col:
        with st.container(border=True):
            st.markdown("##### :material/leaderboard: Klik Batang untuk Drill-Down")
            plot_cat = cat_df_in.sort_values("total_revenue", ascending=True).copy()
            plot_cat["display_revenue"] = plot_cat["total_revenue"].apply(
                lambda v: ui.convert_currency_value(v, currency, idr_rate)
            )
            bar_colors = [
                ui.PALETTE["amber"] if (active_cat and c == active_cat) else ui.PALETTE["teal"]
                for c in plot_cat["category_name"]
            ]
            fig_rank = go.Figure(
                go.Bar(
                    x=plot_cat["display_revenue"],
                    y=plot_cat["category_name"],
                    orientation="h",
                    marker_color=bar_colors,
                    text=[f"{s:.1f}%" for s in plot_cat["revenue_share_pct"]],
                    textposition="outside",
                    cliponaxis=False,
                    customdata=plot_cat[["category_name", "total_invoices", "reference_unit_price"]],
                    hovertemplate=(
                        "<b>%{y}</b><br>"
                        f"Pendapatan: {currency} %{{x:,.2f}}<br>"
                        "Faktur: %{customdata[1]:,} | Harga Satuan USD: $%{customdata[2]:,.2f}<extra></extra>"
                    ),
                )
            )
            max_bar = float(plot_cat["display_revenue"].max()) if not plot_cat.empty else 1.0
            fig_rank.update_xaxes(range=[0, max_bar * 1.28])
            ui.apply_plotly_theme(
                fig_rank,
                height=390,
                xaxis_title=f"Pendapatan ({currency})",
                show_legend=False,
                margin=dict(l=16, r=64, t=18, b=28),
            )
            selection_event = st.plotly_chart(
                fig_rank,
                width="stretch",
                key="sp_cat_bar_select",
                on_select="rerun",
                selection_mode=("points",),
            )

            pts = (
                selection_event.get("selection", {}).get("points", [])
                if isinstance(selection_event, dict)
                else getattr(getattr(selection_event, "selection", None), "points", [])
            )
            if pts:
                clicked_cat = pts[0].get("y")
                if clicked_cat in avail_cats and clicked_cat != active_cat:
                    st.session_state["sp_drill_cat"] = clicked_cat
                    st.rerun(scope="fragment")

    drill_label = active_cat if active_cat else "Semua Kategori Terfilter"
    m_df, demo_df, pay_df = db.fetch_sales_demography_and_payment(
        selected_category=active_cat,
        start_date=start_dt,
        end_date=end_dt,
        years=sel_years,
        categories=sel_cats,
        genders=sel_genders,
        age_groups=sel_ages,
        payment_methods=sel_payments,
    )

    with right_col:
        with st.container(border=True):
            if active_cat:
                ref_row = cat_df_in[cat_df_in["category_name"] == active_cat].iloc[0]
                st.markdown(
                    f"##### :material/zoom_in: Fokus: `{active_cat}` "
                    f"(Satuan `{ui.format_currency(float(ref_row['reference_unit_price']), currency, idr_rate)}` · "
                    f"`{int(ref_row['total_invoices']):,}` faktur · `{float(ref_row['revenue_share_pct']):.2f}%`)"
                )
            else:
                st.markdown(f"##### :material/zoom_in: Rincian: `{drill_label}`")

            d_tab1, d_tab2, d_tab3 = st.tabs(
                [
                    ":material/groups: Demografi",
                    ":material/credit_card: Pembayaran",
                    ":material/timeline: Tren Bulanan",
                ]
            )

            with d_tab1:
                demo_plot = demo_df.copy()
                demo_plot["display_revenue"] = demo_plot["total_revenue"].apply(
                    lambda v: ui.convert_currency_value(v, currency, idr_rate)
                )
                fig_demo = px.bar(
                    demo_plot,
                    x="age_group",
                    y="display_revenue",
                    color="gender",
                    barmode="group",
                    color_discrete_map={"Female": ui.PALETTE["teal"], "Male": ui.PALETTE["navy"]},
                    labels={
                        "age_group": "Kelompok Usia",
                        "display_revenue": f"Pendapatan ({currency})",
                        "gender": "Gender",
                    },
                )
                ui.apply_plotly_theme(fig_demo, height=330)
                st.plotly_chart(fig_demo, width="stretch")

            with d_tab2:
                pay_plot = pay_df.copy()
                pay_plot["display_revenue"] = pay_plot["total_revenue"].apply(
                    lambda v: ui.convert_currency_value(v, currency, idr_rate)
                )
                fig_pay = px.pie(
                    pay_plot,
                    names="payment_method_name",
                    values="display_revenue",
                    hole=0.48,
                    color="payment_method_name",
                    color_discrete_map={
                        "Cash": ui.PALETTE["teal"],
                        "Credit Card": ui.PALETTE["navy"],
                        "Debit Card": ui.PALETTE["amber"],
                    },
                )
                fig_pay.update_traces(textinfo="label+percent")
                ui.apply_plotly_theme(fig_pay, height=330)
                st.plotly_chart(fig_pay, width="stretch")

            with d_tab3:
                m_plot = m_df.copy()
                m_plot["display_revenue"] = m_plot["total_revenue"].apply(
                    lambda v: ui.convert_currency_value(v, currency, idr_rate)
                )
                fig_m = px.area(
                    m_plot,
                    x="period_date",
                    y="display_revenue",
                    markers=True,
                    labels={
                        "period_date": "Bulan",
                        "display_revenue": f"Pendapatan ({currency})",
                    },
                )
                fig_m.update_traces(line_color=ui.PALETTE["navy"])
                ui.apply_plotly_theme(fig_m, height=330, show_legend=False)
                st.plotly_chart(fig_m, width="stretch")


render_category_drilldown_fragment(cat_summary_df)

st.divider()

top_cat = cat_summary_df.iloc[0]
most_freq_cat = cat_summary_df.sort_values("total_invoices", ascending=False).iloc[0]
_, all_demo_df, all_pay_df = db.fetch_sales_demography_and_payment(
    selected_category=None,
    start_date=start_dt,
    end_date=end_dt,
    years=sel_years,
    categories=sel_cats,
    genders=sel_genders,
    age_groups=sel_ages,
    payment_methods=sel_payments,
)
female_rev = float(all_demo_df[all_demo_df["gender"] == "Female"]["total_revenue"].sum())
female_share = 100.0 * female_rev / max(filt_kpis["total_revenue"], 1.0)
top_pay = all_pay_df.iloc[0]

ui.render_insight_box(
    section_title="Kinerja Penjualan, Demografi, & Pembayaran",
    what_happened=(
        f"Pada filter aktif, **{top_cat['category_name']}** menghasilkan pendapatan tertinggi "
        f"(**{ui.format_currency(float(top_cat['total_revenue']), currency, idr_rate)}** / "
        f"**{float(top_cat['revenue_share_pct']):.2f}%**), sementara volume transaksi terbesar "
        f"dicatat oleh **{most_freq_cat['category_name']}** (**{int(most_freq_cat['total_invoices']):,} faktur**)."
    ),
    why_it_happened=(
        f"Pelanggan **Female** menyumbang **{female_share:.1f}%** omzet terfilter, dan pembayaran didominasi "
        f"oleh **{top_pay['payment_method_name']}** (**{float(top_pay['revenue_share_pct']):.1f}%** omzet) "
        "yang konsisten di seluruh kelompok usia produktif (`25-64`)."
    ),
    impact=(
        "Ketergantungan tinggi pada kategori bernilai satuan besar (`Clothing`, `Shoes`, `Technology`) membuat "
        "fluktuasi kecil pada ketersediaan ukuran/stok langsung berdampak signifikan terhadap omzet bulanan."
    ),
    recommendation=(
        "Terapkan bundel promosi lintas kategori (mis. kupon diskon `Shoes`/`Clothing` bagi pembeli `Cosmetics`), "
        "serta optimalkan program loyalitas non-tunai untuk mengonversi transaksi `Cash` bernilai tinggi."
    ),
)

with st.expander("Tabel Ringkasan Kategori Terfilter & Unduh CSV", icon=":material/table_chart:", expanded=True):
    table_df = cat_summary_df.copy()
    table_df["display_revenue"] = table_df["total_revenue"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    table_df["display_aov"] = table_df["avg_order_value"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    st.dataframe(
        table_df[
            [
                "category_name",
                "reference_unit_price",
                "total_invoices",
                "total_units",
                "display_revenue",
                "display_aov",
                "revenue_share_pct",
                "invoice_share_pct",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "category_name": "Kategori",
            "reference_unit_price": st.column_config.NumberColumn("Satuan (USD)", format="$%.2f"),
            "total_invoices": st.column_config.NumberColumn("Faktur", format="%d"),
            "total_units": st.column_config.NumberColumn("Unit", format="%d"),
            "display_revenue": st.column_config.NumberColumn(f"Pendapatan ({currency})", format="%.2f"),
            "display_aov": st.column_config.NumberColumn(f"AOV ({currency})", format="%.2f"),
            "revenue_share_pct": st.column_config.NumberColumn("Omzet (%)", format="%.2f%%"),
            "invoice_share_pct": st.column_config.NumberColumn("Faktur (%)", format="%.2f%%"),
        },
    )
    ui.render_csv_download(
        table_df,
        filename="pacifica_kinerja_penjualan_kategori.csv",
        label="Unduh Tabel Kinerja Penjualan (CSV)",
        key="dl_sales_cat_csv",
    )
