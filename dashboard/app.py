"""Halaman Utama (Ringkasan Eksekutif) Dashboard Pacifica Retail Data Warehouse."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import components as ui  # noqa: E402
import queries as db  # noqa: E402

st.set_page_config(
    page_title="Pacifica Retail BI — Ringkasan Eksekutif",
    page_icon=":material/analytics:",
    layout="wide",
    initial_sidebar_state="expanded",
)

ui.inject_custom_css()

# Sidebar: Navigasi Material, Kontrol Mata Uang UI & Reset
ui.render_sidebar_navigation()
currency, idr_rate = ui.render_currency_sidebar()
st.sidebar.divider()
ui.render_reset_filters_button(
    defaults={
        "ui_currency": "USD ($)",
        "ui_idr_rate": ui.DEFAULT_IDR_RATE,
    },
    button_key="reset_exec_home",
)
st.sidebar.caption(
    "Pilih halaman di panel Navigasi untuk menelusuri **Kinerja Penjualan**, "
    "**Hari Libur & Akhir Pekan**, atau **Segmen Lintas Kanal**."
)

# Header Eksekutif & Badge Transparansi
ui.render_page_header(
    title="Pacifica Retail Analytics — Ringkasan Eksekutif",
    subtitle=(
        "Pusat pemantauan kinerja penjualan ritel Golden Bay Galleria (2021-01-01 s.d. 2023-03-08) "
        "dan evaluasi audiens iklan digital simulasi berbasis Data Mart terverifikasi."
    ),
    show_ads_badge=True,
)

# Ambil Data Terpusat dari schema mart (via role_bi_viewer)
kpis = db.fetch_executive_kpis()
monthly_df = db.fetch_executive_monthly_sparklines()
cat_df = db.fetch_sales_by_category()

# Sparkline khusus bulan kalender penuh (mengecualikan bulan parsial 2023-03 yang hanya 8 hari)
spark_df = monthly_df[monthly_df["year_month"] < "2023-03"].copy()

rev_spark = [
    ui.convert_currency_value(v, currency, idr_rate) for v in spark_df["total_revenue"].tolist()
]
inv_spark = spark_df["total_invoices"].astype(float).tolist()
unit_spark = spark_df["total_units"].astype(float).tolist()
aov_spark = [
    ui.convert_currency_value(v, currency, idr_rate) for v in spark_df["avg_order_value"].tolist()
]
daily_spark = [
    ui.convert_currency_value(v, currency, idr_rate) for v in spark_df["avg_daily_revenue"].tolist()
]

# 6 Kartu KPI Utama (grid 3x2 seragam, tanpa panah arah pada label statis)
st.markdown("### :material/monitoring: Indikator Kinerja Utama (KPI Terverifikasi)")
r1c1, r1c2, r1c3 = st.columns(3, gap="medium")
with r1c1:
    st.metric(
        label="Total Pendapatan Ritel",
        value=ui.format_currency(kpis["total_revenue"], currency, idr_rate),
        delta="Periode 797 hari (Jan 2021 – Mar 2023)",
        delta_color="off",
        delta_arrow="off",
        icon=":material/payments:",
        border=True,
        chart_data=rev_spark,
        chart_type="area",
        help=(
            f"Total nilai penjualan dari 99.457 faktur (aturan sales_amount = price). "
            f"Rekonsiliasi USD: ${kpis['total_revenue']:,.2f}. "
            "Sparkline menampilkan tren bulan kalender penuh (Jan 2021 – Feb 2023)."
        ),
    )
with r1c2:
    st.metric(
        label="Total Faktur Transaksi",
        value=ui.format_int(kpis["total_invoices"]),
        delta="Relasi 1:1 faktur & pelanggan",
        delta_color="off",
        delta_arrow="off",
        icon=":material/receipt_long:",
        border=True,
        chart_data=inv_spark,
        chart_type="line",
        help=(
            "Jumlah seluruh faktur valid sepanjang 797 hari operasi. "
            "Sparkline menampilkan tren bulan kalender penuh (Jan 2021 – Feb 2023)."
        ),
    )
with r1c3:
    units_per_inv = kpis["total_units"] / max(kpis["total_invoices"], 1)
    st.metric(
        label="Total Unit Produk Terjual",
        value=ui.format_int(kpis["total_units"]),
        delta=f"~{units_per_inv:.2f} unit/faktur · {len(cat_df)} kategori aktif",
        delta_color="off",
        delta_arrow="off",
        icon=":material/inventory_2:",
        border=True,
        chart_data=unit_spark,
        chart_type="area",
        help=(
            "Akumulasi kuantitas barang yang terjual di seluruh kategori. "
            "Sparkline menampilkan tren bulan kalender penuh (Jan 2021 – Feb 2023)."
        ),
    )

r2c1, r2c2, r2c3 = st.columns(3, gap="medium")
with r2c1:
    st.metric(
        label="Rata-rata Nilai Faktur (AOV)",
        value=ui.format_currency(kpis["avg_order_value"], currency, idr_rate),
        delta="Rata-rata pendapatan per faktur",
        delta_color="off",
        delta_arrow="off",
        icon=":material/shopping_bag:",
        border=True,
        chart_data=aov_spark,
        chart_type="line",
        help=(
            "Total pendapatan dibagi jumlah faktur (Average Order Value). "
            "Sparkline menampilkan tren bulan kalender penuh (Jan 2021 – Feb 2023)."
        ),
    )
with r2c2:
    st.metric(
        label=f"Omzet Harian ({kpis['active_days']} Hari)",
        value=ui.format_currency(kpis["avg_daily_revenue"], currency, idr_rate),
        delta="Rata-rata omzet per hari operasi",
        delta_color="off",
        delta_arrow="off",
        icon=":material/calendar_today:",
        border=True,
        chart_data=daily_spark,
        chart_type="area",
        help=(
            f"Dihitung di atas kalender kontinu 797 hari (2021-01-01 s.d. 2023-03-08) "
            f"dengan {kpis['dense_daily_rows']:,} baris dense ({kpis['zero_filled_rows']} baris bernilai 0). "
            "Sparkline menampilkan tren bulan kalender penuh (Jan 2021 – Feb 2023)."
        ),
    )
with r2c3:
    valid_pct = 100.0 * kpis["valid_ads_users"] / max(kpis["total_ads_users"], 1)
    st.metric(
        label="Audiens Iklan (SINTETIS)",
        value=f"{ui.format_int(kpis['total_ads_users'])} User",
        delta=f"{kpis['valid_ads_users']:,} Valid ({valid_pct:.1f}%) · {kpis['anomaly_ads_users']:,} Anomali",
        delta_color="off",
        delta_arrow="off",
        icon=":material/campaign:",
        border=True,
        help="Dataset iklan bersifat simulasi (snapshot statis); baris anomali ditandai pada kolom quality_flag dan tidak dibuang.",
    )

st.divider()

# Visualisasi Tingkat Tinggi: Judul di luar canvas Plotly agar bebas overlap toolbar
col_trend, col_cat = st.columns([1.3, 1.0], gap="large")

with col_trend:
    with st.container(border=True):
        st.markdown("##### :material/show_chart: Tren Pendapatan Ritel Bulanan")
        monthly_plot = monthly_df.copy()
        monthly_plot["display_revenue"] = monthly_plot["total_revenue"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=monthly_plot["period_start"],
                y=monthly_plot["display_revenue"],
                mode="lines+markers",
                name=f"Pendapatan ({currency})",
                line=dict(color=ui.PALETTE["teal"], width=3),
                marker=dict(size=6, color=ui.PALETTE["navy"]),
                fill="tozeroy",
                fillcolor="rgba(15, 118, 110, 0.11)",
                customdata=monthly_plot[["year_month", "total_invoices", "days_in_month"]],
                hovertemplate=(
                    "<b>Periode %{customdata[0]}</b> (%{customdata[2]} hari)<br>"
                    f"Pendapatan: {currency} %{{y:,.2f}}<br>"
                    "Faktur: %{customdata[1]:,}<extra></extra>"
                ),
            )
        )
        ui.apply_plotly_theme(
            fig_trend,
            height=385,
            yaxis_title=f"Pendapatan ({currency})",
            show_legend=False,
        )
        fig_trend.update_xaxes(
            rangeslider_visible=True,
            rangeselector=dict(
                buttons=[
                    dict(count=6, label="6B", step="month", stepmode="backward"),
                    dict(count=1, label="1T", step="year", stepmode="backward"),
                    dict(step="all", label="Semua"),
                ]
            ),
        )
        st.plotly_chart(fig_trend, width="stretch")
        st.caption(
            "Geser *Range Slider* untuk zoom. Catatan: Maret 2023 hanya mencakup 8 hari pertama (`2023-03-01` s.d. `2023-03-08`)."
        )

with col_cat:
    with st.container(border=True):
        st.markdown("##### :material/bar_chart: Kontribusi 8 Kategori Produk")
        cat_plot = cat_df.sort_values("total_revenue", ascending=True).copy()
        cat_plot["display_revenue"] = cat_plot["total_revenue"].apply(
            lambda v: ui.convert_currency_value(v, currency, idr_rate)
        )
        fig_cat = go.Figure(
            go.Bar(
                x=cat_plot["display_revenue"],
                y=cat_plot["category_name"],
                orientation="h",
                marker_color=ui.PALETTE["navy"],
                text=[f"{p:.1f}%" for p in cat_plot["revenue_share_pct"]],
                textposition="outside",
                cliponaxis=False,
                customdata=cat_plot[["total_invoices", "revenue_share_pct"]],
                hovertemplate=(
                    "<b>%{y}</b><br>"
                    f"Pendapatan: {currency} %{{x:,.2f}} (%{{customdata[1]:.2f}}%)<br>"
                    "Faktur: %{customdata[0]:,}<extra></extra>"
                ),
            )
        )
        max_x = float(cat_plot["display_revenue"].max()) if not cat_plot.empty else 1.0
        fig_cat.update_xaxes(range=[0, max_x * 1.28])
        ui.apply_plotly_theme(
            fig_cat,
            height=385,
            xaxis_title=f"Pendapatan ({currency})",
            show_legend=False,
            margin=dict(l=16, r=64, t=18, b=28),
        )
        st.plotly_chart(fig_cat, width="stretch")
        st.caption("Tiga kategori teratas (`Clothing`, `Shoes`, `Technology`) menyumbang 94,80% omzet.")

# Narasi Insight 4-Tahap Berwarna Pastel & Berikon Material
top3_df = cat_df.head(3)
top3_share = float(top3_df["revenue_share_pct"].sum())
top1_row = cat_df.iloc[0]

ui.render_insight_box(
    section_title="Peta Kinerja Bisnis Pacifica Retail (2021–2023)",
    what_happened=(
        f"Sepanjang **{kpis['active_days']} hari** operasi, Golden Bay Galleria membukukan "
        f"**{ui.format_currency(kpis['total_revenue'], currency, idr_rate)}** dari "
        f"**{kpis['total_invoices']:,} faktur**. Kategori **{top1_row['category_name']}** memimpin "
        f"dengan porsi **{top1_row['revenue_share_pct']:.2f}%**."
    ),
    why_it_happened=(
        "Struktur harga satuan berjenjang tajam: `Technology` (`$1,050.00`), `Shoes` (`$600.17`), "
        "dan `Clothing` (`$300.08`) memiliki nilai per unit jauh di atas kategori trafik harian "
        "seperti `Cosmetics` (`$40.66`) atau `Food & Beverage` (`$5.23`)."
    ),
    impact=(
        f"**{top3_share:.2f}%** pendapatan terkonsentrasi pada 3 kategori utama, sementara "
        f"pada data iklan simulasi ditemukan **{kpis['anomaly_ads_users']:,} baris anomali "
        f"({100.0 * kpis['anomaly_ads_users'] / kpis['total_ads_users']:.2f}%)** yang harus dipisahkan saat evaluasi."
    ),
    recommendation=(
        "Jaga ketersediaan stok pada 3 kategori penopang omzet, manfaatkan kategori berfrekuensi tinggi "
        "(`Cosmetics` & `Food & Beverage`) untuk cross-selling, dan audit kualitas pelacakan iklan digital."
    ),
)

# Navigasi Cepat ke 3 Halaman Analitik (judul 1 baris + tinggi lega agar link CTA 100% tampil)
st.markdown("### :material/grid_view: Jelajahi Modul Analitik Mendalam")
nav1, nav2, nav3 = st.columns(3, gap="medium")
with nav1:
    with st.container(border=True, height=225):
        st.markdown("#### :material/trending_up: 1. Kinerja Penjualan")
        st.write(
            "Tren waktu multi-granularitas, animasi bulanan kategori, "
            "serta *click-to-drilldown* demografi & pembayaran."
        )
        st.page_link(
            "pages/1_Sales_Performance.py",
            label="Buka Kinerja Penjualan",
            icon=":material/arrow_forward:",
        )
with nav2:
    with st.container(border=True, height=225):
        st.markdown("#### :material/event_available: 2. Hari Libur")
        st.write(
            "Perbandingan **rata-rata omzet & faktur per hari** hari libur vs "
            "akhir pekan, disertai **Simulator What-If**."
        )
        st.page_link(
            "pages/2_Holiday_Sales.py",
            label="Buka Analisis Hari Libur",
            icon=":material/arrow_forward:",
        )
with nav3:
    with st.container(border=True, height=225):
        st.markdown("#### :material/hub: 3. Lintas Kanal")
        st.write(
            "Komposisi ritel vs iklan sintetis, toggle eksklusi anomali "
            "`quality_flag`, dan matriks 12 pita engagement."
        )
        st.page_link(
            "pages/3_Cross_Channel_Segment.py",
            label="Buka Segmen Lintas Kanal",
            icon=":material/arrow_forward:",
        )

# Tabel Ringkasan Eksekutif & Unduh CSV + Metodologi Governance
with st.expander("Tabel Ringkasan 8 Kategori Produk & Ekspor CSV", icon=":material/table_chart:", expanded=False):
    export_df = cat_df.copy()
    export_df["display_revenue"] = export_df["total_revenue"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    st.dataframe(
        export_df[
            [
                "category_name",
                "reference_unit_price",
                "total_invoices",
                "total_units",
                "display_revenue",
                "revenue_share_pct",
                "invoice_share_pct",
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "category_name": "Kategori",
            "reference_unit_price": st.column_config.NumberColumn("Harga Satuan (USD)", format="$%.2f"),
            "total_invoices": st.column_config.NumberColumn("Faktur", format="%d"),
            "total_units": st.column_config.NumberColumn("Unit", format="%d"),
            "display_revenue": st.column_config.NumberColumn(f"Pendapatan ({currency})", format="%.2f"),
            "revenue_share_pct": st.column_config.NumberColumn("Porsi Omzet (%)", format="%.2f%%"),
            "invoice_share_pct": st.column_config.NumberColumn("Porsi Faktur (%)", format="%.2f%%"),
        },
    )
    ui.render_csv_download(
        export_df,
        filename="pacifica_ringkasan_kategori_eksekutif.csv",
        label="Unduh Ringkasan Kategori Eksekutif (CSV)",
        key="dl_exec_cat_csv",
    )

with st.expander("Catatan Metodologi, Tata Kelola RBAC, & Transparansi Data", icon=":material/verified_user:", expanded=False):
    st.markdown(
        """
        - **Isolasi Akses Data (*Least Privilege*):** Dashboard ini hanya terhubung ke PostgreSQL 18 melalui
          role **`role_bi_viewer`** yang dibatasi ketat hanya membaca **`schema mart`**.
        - **Aturan Perhitungan Penjualan:** Nilai `price` pada sistem sumber adalah nilai total baris transaksi
          (`sales_amount = price`, tidak dikalikan ulang dengan `quantity`; `unit_price = price / quantity`).
        - **Kalender Harian *Zero-Filled*:** Analisis harian dibangun di atas `6.376` baris (`797` hari × `8` kategori,
          termasuk `5` kombinasi tanggal-kategori bernilai `0`) agar pembagi rata-rata harian tidak bias.
        - **Transparansi Adaptasi & Data Sintetis:** Lokasi transaksi diseragamkan ke satu mal fiktif
          (**Golden Bay Galleria**, California, AS) dalam USD simulasi. Seluruh data iklan digital (`10.000` user)
          bersifat **SINTETIS / SIMULASI** tanpa ID pelanggan bersama (`customer_id != user_id`).
        """
    )
