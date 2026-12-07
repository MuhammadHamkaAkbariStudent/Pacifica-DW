"""Halaman 3: Perbandingan Segmen Lintas Kanal (Ritel vs Iklan Sintetis) & Kualitas Data Iklan."""

from __future__ import annotations

import sys
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
if str(DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(DASHBOARD_DIR))

import components as ui  # noqa: E402
import queries as db  # noqa: E402

st.set_page_config(
    page_title="Segmen Lintas Kanal — Pacifica Retail BI",
    page_icon=":material/hub:",
    layout="wide",
    initial_sidebar_state="expanded",
)

ui.inject_custom_css()
ui.render_sidebar_navigation()

MODE_ALL_ADS = "Semua Data Termasuk Anomali (10,000 user)"
MODE_VALID_ONLY = "Hanya Data Valid (7,157 user)"

opts = db.fetch_filter_options()

CROSS_DEFAULTS = {
    "ui_currency": "USD ($)",
    "ui_idr_rate": ui.DEFAULT_IDR_RATE,
    "cc_ads_mode": MODE_ALL_ADS,
    "cc_genders": [],
    "cc_age_groups": [],
    "cc_heatmap_metric": "Jumlah Pengguna Iklan",
}
for k, v in CROSS_DEFAULTS.items():
    if k not in st.session_state:
        st.session_state[k] = v

currency, idr_rate = ui.render_currency_sidebar()

st.sidebar.divider()
st.sidebar.markdown("##### :material/filter_alt: Filter Segmen Demografi")
ui.render_reset_filters_button(CROSS_DEFAULTS, button_key="reset_cross_channel_page")

sel_genders = tuple(
    st.sidebar.multiselect(
        "Gender Segmen",
        options=opts["genders"],
        key="cc_genders",
        placeholder="Semua (pilih untuk filter)",
    )
)
sel_ages = tuple(
    st.sidebar.multiselect(
        "Kelompok Usia Segmen",
        options=opts["age_groups"],
        key="cc_age_groups",
        placeholder="Semua (pilih untuk filter)",
    )
)

ui.render_page_header(
    title="3. Perbandingan Segmen Lintas Kanal (Ritel vs Iklan Sintetis)",
    subtitle=(
        "Evaluasi keselarasan komposisi pembeli ritel Golden Bay Galleria dengan distribusi audiens iklan "
        "digital simulasi pada dimensi bersama (Conformed Dimension: Gender × Kelompok Usia)."
    ),
    show_ads_badge=True,
)

# Banner Disclaimer Tegas & Permanen
ui.render_synthetic_ads_disclaimer()

# Toggle Utama Kualitas Data Iklan di baris penuh agar label 100% utuh (tidak terpotong)
with st.container(border=True):
    st.markdown("##### :material/fact_check: Kontrol Cakupan Data Iklan")
    ads_mode = st.segmented_control(
        "Pilih Mode Cakupan Baris Iklan:",
        options=[MODE_ALL_ADS, MODE_VALID_ONLY],
        key="cc_ads_mode",
        label_visibility="collapsed",
        help="Mengatur penyertaan atau pengecualian baris anomali berdasarkan kolom audit quality_flag.",
    ) or MODE_ALL_ADS

    exclude_anomalies = ads_mode == MODE_VALID_ONLY
    if exclude_anomalies:
        st.success(
            "**Mode Aktif: Hanya Baris VALID (`7,157` user).** Sebanyak `2,843` baris anomali iklan "
            "dikecualikan dari perhitungan porsi audiens, rata-rata tayangan/klik/konversi, dan matriks engagement.",
            icon=":material/verified:",
        )
    else:
        st.info(
            "**Mode Aktif: Semua Baris Rekonsiliasi (`10,000` user).** Mencakup `7,157` baris `VALID` dan "
            "`2,843` baris berpenanda anomali. Klik opsi kedua di atas untuk mengecualikan anomali.",
            icon=":material/info:",
        )

seg_df = db.fetch_cross_channel_segments(genders=sel_genders, age_groups=sel_ages)
eng_df, qual_df = db.fetch_engagement_and_quality_distribution(
    exclude_anomalies=exclude_anomalies,
    genders=sel_genders,
    age_groups=sel_ages,
)

if seg_df.empty:
    st.warning("Tidak ada segmen demografi untuk filter saat ini. Klik **Reset Semua Filter** di sidebar.")
    st.stop()

user_col = "valid_ads_user_count" if exclude_anomalies else "ads_user_count"
views_col = "valid_avg_views_per_day" if exclude_anomalies else "avg_views_per_day"
clicks_col = "valid_avg_clicks_per_day" if exclude_anomalies else "avg_clicks_per_day"
conv_col = "valid_avg_conversion_rate" if exclude_anomalies else "avg_conversion_rate"

seg_work = seg_df.copy()
total_filt_sales = float(seg_work["total_sales_amount"].sum())
total_filt_inv = int(seg_work["total_invoices"].sum())
total_filt_ads_active = int(seg_work[user_col].sum())
total_filt_ads_all = int(seg_work["ads_user_count"].sum())
total_filt_anomalies = int(seg_work["anomaly_ads_user_count"].sum())

seg_work["active_sales_share_pct"] = (
    100.0 * seg_work["total_sales_amount"] / total_filt_sales if total_filt_sales > 0 else 0.0
)
seg_work["active_ads_share_pct"] = (
    100.0 * seg_work[user_col] / total_filt_ads_active if total_filt_ads_active > 0 else 0.0
)
seg_work["short_segment"] = (
    seg_work["gender"].str[0] + " · " + seg_work["age_group"]
)

weighted_views = (
    float((seg_work[views_col] * seg_work[user_col]).sum()) / total_filt_ads_active
    if total_filt_ads_active > 0
    else 0.0
)
weighted_clicks = (
    float((seg_work[clicks_col] * seg_work[user_col]).sum()) / total_filt_ads_active
    if total_filt_ads_active > 0
    else 0.0
)
weighted_conv = (
    float((seg_work[conv_col] * seg_work[user_col]).sum()) / total_filt_ads_active
    if total_filt_ads_active > 0
    else 0.0
)

# 6 KPI Lintas Kanal ditata lega dalam grid 3x2 agar bebas ellipsis 100%
k1, k2, k3 = st.columns(3, gap="medium")
with k1:
    st.metric(
        "Pendapatan Ritel Terfilter",
        ui.format_currency(total_filt_sales, currency, idr_rate),
        delta=f"{len(seg_work)} segmen demografi aktif",
        delta_color="off",
        delta_arrow="off",
        icon=":material/payments:",
        border=True,
    )
with k2:
    st.metric(
        "Faktur Penjualan Ritel",
        ui.format_int(total_filt_inv),
        delta="Basis transaksi kasir mal",
        delta_color="off",
        delta_arrow="off",
        icon=":material/receipt_long:",
        border=True,
    )
with k3:
    st.metric(
        "Audiens Iklan Aktif",
        f"{ui.format_int(total_filt_ads_active)} User",
        delta="Hanya baris VALID" if exclude_anomalies else "Semua baris (termasuk anomali)",
        delta_color="off",
        delta_arrow="off",
        icon=":material/groups:",
        border=True,
    )

k4, k5, k6 = st.columns(3, gap="medium")
with k4:
    anom_pct = 100.0 * total_filt_anomalies / max(total_filt_ads_all, 1)
    st.metric(
        "Baris Anomali Iklan",
        f"{ui.format_int(total_filt_anomalies)} User",
        delta=f"{anom_pct:.2f}% ({'Dikecualikan' if exclude_anomalies else 'Disertakan'})",
        delta_color="off",
        delta_arrow="off",
        icon=":material/warning:",
        border=True,
    )
with k5:
    st.metric(
        "Rata-rata Views / Clicks Harian",
        f"{weighted_views:.2f} / {weighted_clicks:.2f}",
        delta="Per user per hari (simulasi)",
        delta_color="off",
        delta_arrow="off",
        icon=":material/visibility:",
        border=True,
    )
with k6:
    st.metric(
        "Rata-rata Konversi Iklan",
        f"{weighted_conv:.2f}%",
        delta="Rata-rata tingkat konversi",
        delta_color="off",
        delta_arrow="off",
        icon=":material/percent:",
        border=True,
        help="Metrik purchase_conversion_rate bersifat non-aditif (AVG), hanya disajikan sebagai rata-rata tertimbang dan tidak pernah dijumlahkan.",
    )

both_df = seg_work[seg_work["coverage_scope"] == "Sales and Ads"].copy()
sales_only_df = seg_work[seg_work["coverage_scope"] == "Sales only"].copy()
ads_only_df = seg_work[seg_work["coverage_scope"] == "Ads only"].copy()

# Visual 1: Perbandingan Berdampingan 12 Segmen Bersama (Sales and Ads)
st.markdown("### :material/compare_arrows: Perbandingan 12 Segmen Bersama (Penjualan & Iklan)")
st.caption(
    "Menampilkan 12 dari 16 segmen demografi ritel yang beririsan langsung dengan data audiens iklan "
    "(4 segmen lainnya—usia Unknown dan 70+—ditampilkan terpisah di bawah)."
)
c_share, c_metric = st.columns([1.3, 1.0], gap="large")

with c_share:
    with st.container(border=True):
        st.markdown("##### :material/bar_chart: Porsi Omzet Ritel (%) vs Porsi Audiens Iklan (%)")
        if both_df.empty:
            st.info("Tidak ada segmen `Sales and Ads` pada pilihan filter saat ini.")
        else:
            fig_comp = go.Figure()
            fig_comp.add_trace(
                go.Bar(
                    x=both_df["short_segment"],
                    y=both_df["active_sales_share_pct"],
                    name="Porsi Omzet Ritel (%)",
                    marker_color=ui.PALETTE["teal"],
                    customdata=both_df[["segment_label", "total_invoices"]],
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "Porsi Omzet Ritel: %{y:.2f}%<br>"
                        "Faktur Ritel: %{customdata[1]:,}<extra></extra>"
                    ),
                )
            )
            fig_comp.add_trace(
                go.Bar(
                    x=both_df["short_segment"],
                    y=both_df["active_ads_share_pct"],
                    name="Porsi Audiens Iklan (%)",
                    marker_color=ui.PALETTE["amber"],
                    customdata=both_df[["segment_label", user_col]],
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "Porsi Audiens Iklan: %{y:.2f}%<br>"
                        "Jumlah User Iklan: %{customdata[1]:,}<extra></extra>"
                    ),
                )
            )
            fig_comp.update_layout(barmode="group")
            ui.apply_plotly_theme(
                fig_comp,
                height=385,
                yaxis_title="Porsi terhadap Total Terfilter (%)",
                margin=dict(l=16, r=20, t=24, b=66),
            )
            fig_comp.update_xaxes(tickmode="linear", tickangle=-38)
            st.plotly_chart(fig_comp, width="stretch")

with c_metric:
    with st.container(border=True):
        st.markdown("##### :material/bubble_chart: Peta Interaksi Iklan (Views vs Avg Konversi %)")
        if both_df.empty:
            st.info("Tidak ada data metrik iklan untuk segmen `Sales and Ads`.")
        else:
            fig_conv = px.scatter(
                both_df,
                x=views_col,
                y=conv_col,
                size=user_col,
                color="gender",
                hover_name="segment_label",
                hover_data={
                    "gender": False,
                    "age_group": False,
                    views_col: ":.2f",
                    clicks_col: ":.2f",
                    conv_col: ":.2f",
                    user_col: ":,",
                },
                size_max=26,
                color_discrete_map={"Female": ui.PALETTE["teal"], "Male": ui.PALETTE["navy"]},
                labels={
                    views_col: "Rata-rata Views / Hari",
                    clicks_col: "Rata-rata Clicks / Hari",
                    conv_col: "Rata-rata Konversi (%)",
                    user_col: "User Iklan",
                    "gender": "Gender",
                },
            )
            fig_conv.update_traces(
                marker=dict(opacity=0.82, line=dict(width=1.5, color="#FFFFFF"))
            )
            ui.apply_plotly_theme(
                fig_conv,
                height=385,
                margin=dict(l=16, r=20, t=24, b=66),
            )
            st.plotly_chart(fig_conv, width="stretch")
            st.caption("Arahkan kursor ke tiap gelembung untuk melihat detail segmen, views, clicks, dan konversi.")

# Visual 2: Pemisahan Tegas Segmen Non-Irisan (Sales only vs Ads only)
st.markdown("### :material/splitscreen: Pemisahan Segmen Non-Irisan (`Sales only` vs `Ads only`)")
so_col, ao_col = st.columns(2, gap="large")

with so_col:
    with st.container(border=True, height=345):
        st.markdown("#### :material/storefront: `Sales only` (Usia `Unknown`)")
        if sales_only_df.empty:
            st.caption("Segmen `Unknown` tidak termasuk dalam filter usia saat ini.")
        else:
            so_inv = int(sales_only_df["total_invoices"].sum())
            so_rev = float(sales_only_df["total_sales_amount"].sum())
            so_pct = 100.0 * so_rev / max(total_filt_sales, 1.0)
            st.markdown(
                '<div class="scope-card-sales">'
                f"Terdapat <strong>{so_inv:,} faktur ritel</strong> senilai "
                f"<strong>{ui.format_currency(so_rev, currency, idr_rate)}</strong> "
                f"(<code>{so_pct:.2f}%</code> omzet) dengan usia kosong di kasir "
                "(<code>age IS NULL</code> → <code>Unknown</code>), tanpa padanan di data iklan (<code>0</code> user)."
                "</div>",
                unsafe_allow_html=True,
            )
            st.dataframe(
                sales_only_df[["gender", "age_group", "total_invoices", "total_sales_amount", "ads_user_count"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "gender": "Gender",
                    "age_group": "Usia",
                    "total_invoices": st.column_config.NumberColumn("Faktur", format="%d"),
                    "total_sales_amount": st.column_config.NumberColumn("Omzet (USD)", format="$%.2f"),
                    "ads_user_count": st.column_config.NumberColumn("User Iklan", format="%d"),
                },
            )

with ao_col:
    with st.container(border=True, height=345):
        st.markdown("#### :material/campaign: `Ads only` (Usia `70+`)")
        if ads_only_df.empty:
            st.caption("Segmen `70+` tidak termasuk dalam filter usia saat ini.")
        else:
            ao_users = int(ads_only_df[user_col].sum())
            ao_share = float(ads_only_df["active_ads_share_pct"].sum())
            st.markdown(
                '<div class="scope-card-ads">'
                f"Terdapat <strong>{ao_users:,} pengguna iklan simulasi</strong> "
                f"(<strong>{ao_share:.2f}%</strong> audiens aktif) berusia <code>70–80</code> tahun "
                "(<code>70+</code>), namun rentang usia pembeli kasir mal hanya <code>18–69</code> tahun (<code>0</code> faktur)."
                "</div>",
                unsafe_allow_html=True,
            )
            st.dataframe(
                ads_only_df[["gender", "age_group", "total_invoices", user_col, conv_col]],
                width="stretch",
                hide_index=True,
                column_config={
                    "gender": "Gender",
                    "age_group": "Usia",
                    "total_invoices": st.column_config.NumberColumn("Faktur", format="%d"),
                    user_col: st.column_config.NumberColumn("User Iklan", format="%d"),
                    conv_col: st.column_config.NumberColumn("Avg Konversi (%)", format="%.2f%%"),
                },
            )

st.divider()

# Visual 3: Distribusi 12 Pita DIM_ENGAGEMENT_LEVEL & Diagnostik 4 quality_flag (tinggi sejajar)
st.markdown("### :material/grid_on: Distribusi 12 Pita Engagement & Diagnostik `quality_flag`")
e_col, q_col = st.columns([1.2, 1.0], gap="large")

with e_col:
    with st.container(border=True, height=500):
        st.markdown(
            f"##### :material/view_comfy: Heatmap 12 Pita Engagement "
            f"({'Hanya VALID' if exclude_anomalies else 'Semua Baris'})"
        )
        hm_metric = st.segmented_control(
            "Metrik Heatmap:",
            options=["Jumlah Pengguna Iklan", "Rata-rata Konversi (%)"],
            key="cc_heatmap_metric",
            label_visibility="collapsed",
        ) or "Jumlah Pengguna Iklan"

        if eng_df.empty:
            st.info("Tidak ada data pita engagement untuk filter ini.")
        else:
            val_field = "ads_user_count" if hm_metric == "Jumlah Pengguna Iklan" else "avg_conversion_rate"
            view_order = ["0-5", "6-10", "11-15", "16-20"]
            click_order = ["0-1", "2-3", "4-5"]
            piv = (
                eng_df.pivot(index="view_band", columns="click_band", values=val_field)
                .reindex(index=view_order, columns=click_order)
                .fillna(0)
            )
            text_fmt = ".0f" if val_field == "ads_user_count" else ".2f"
            fig_hm = px.imshow(
                piv,
                text_auto=text_fmt,
                aspect="auto",
                color_continuous_scale="Teal",
                labels=dict(
                    x="Klik / Hari (click_band)",
                    y="Tayangan / Hari",
                    color="User" if val_field == "ads_user_count" else "Konv %",
                ),
            )
            ui.apply_plotly_theme(
                fig_hm,
                height=340,
                margin=dict(l=24, r=16, t=14, b=36),
            )
            st.plotly_chart(fig_hm, width="stretch")

with q_col:
    with st.container(border=True, height=500):
        st.markdown("##### :material/rule: Profil 4 Label `quality_flag` Iklan")
        st.caption(
            "Seluruh baris anomali tetap dipertahankan di DW sesuai aturan tata kelola kualitas data."
        )
        if qual_df.empty:
            st.info("Tidak ada data quality_flag untuk filter ini.")
        else:
            q_plot = qual_df.sort_values("ads_user_count", ascending=True).copy()
            flag_colors = [
                ui.PALETTE["emerald"] if f == "VALID" else ui.PALETTE["coral"]
                for f in q_plot["quality_flag"]
            ]
            fig_q = go.Figure(
                go.Bar(
                    x=q_plot["ads_user_count"],
                    y=q_plot["quality_flag"],
                    orientation="h",
                    marker_color=flag_colors,
                    text=[
                        f"{cnt:,} ({pct:.1f}%)"
                        for cnt, pct in zip(q_plot["ads_user_count"], q_plot["user_share_pct"])
                    ],
                    textposition="outside",
                    cliponaxis=False,
                    hovertemplate=(
                        "<b>%{y}</b><br>"
                        "Jumlah User: %{x:,}<br>"
                        "Avg Views: %{customdata[0]:.2f} | Avg Clicks: %{customdata[1]:.2f} | Avg Conv: %{customdata[2]:.2f}%<extra></extra>"
                    ),
                    customdata=q_plot[["avg_views_per_day", "avg_clicks_per_day", "avg_conversion_rate"]],
                )
            )
            max_q = float(q_plot["ads_user_count"].max()) if not q_plot.empty else 1.0
            fig_q.update_xaxes(range=[0, max_q * 1.42], tickformat="~s", tickangle=0)
            ui.apply_plotly_theme(
                fig_q,
                height=340,
                xaxis_title="Jumlah Pengguna",
                show_legend=False,
                margin=dict(l=16, r=86, t=14, b=36),
            )
            st.plotly_chart(fig_q, width="stretch")

st.divider()

female_sales_pct = float(seg_work[seg_work["gender"] == "Female"]["active_sales_share_pct"].sum())
female_ads_pct = float(seg_work[seg_work["gender"] == "Female"]["active_ads_share_pct"].sum())
ads_70_pct = float(ads_only_df["active_ads_share_pct"].sum()) if not ads_only_df.empty else 0.0

ui.render_insight_box(
    section_title="Asosiasi Segmen Ritel vs Audiens Iklan Simulasi",
    what_happened=(
        f"Segmen **Female** menghasilkan **{female_sales_pct:.1f}%** omzet ritel, namun hanya menerima "
        f"**{female_ads_pct:.1f}%** porsi audiens iklan simulasi. Selain itu, **{ads_70_pct:.1f}%** audiens iklan "
        "berada di segmen **`70+` (`Ads only`)** yang memiliki **`0` transaksi** di kasir ritel."
    ),
    why_it_happened=(
        "Distribusi dataset iklan sintetis dibuat merata antar-gender dan mencakup usia `18–80` tahun, "
        f"serta mengandung **{total_filt_anomalies:,} baris anomali ({anom_pct:.2f}%)** seperti konversi positif "
        "tanpa klik (`CONVERSION_WITHOUT_CLICKS`) dan klik melebihi tayangan (`CLICKS_GT_VIEWS`)."
    ),
    impact=(
        "Jika ketimpangan alokasi ini terjadi pada kampanye nyata, anggaran iklan akan kurang optimal karena "
        "porsi tayangan tersedot ke segmen non-pembeli (`70+`) sementara segmen inti (`Female 25–64`) kurang terpapar."
    ),
    recommendation=(
        "Selaraskan penargetan audiens iklan ke segmen kontributor utama ritel (`Female` & `Male` usia `25–64`), "
        "aktifkan validasi event iklan untuk menekan anomali `quality_flag`, dan gunakan mode **Hanya Data Valid** saat pelaporan."
    ),
)

with st.expander("Tabel Ringkasan 16 Segmen Lintas Kanal & Unduh CSV", icon=":material/table_chart:", expanded=True):
    export_seg = seg_work[
        [
            "coverage_scope",
            "gender",
            "age_group",
            "total_invoices",
            "total_sales_amount",
            "active_sales_share_pct",
            "ads_user_count",
            "valid_ads_user_count",
            "anomaly_ads_user_count",
            "active_ads_share_pct",
            views_col,
            clicks_col,
            conv_col,
        ]
    ].copy()
    export_seg["display_sales_amount"] = export_seg["total_sales_amount"].apply(
        lambda v: round(ui.convert_currency_value(v, currency, idr_rate), 2)
    )
    st.dataframe(
        export_seg[
            [
                "coverage_scope",
                "gender",
                "age_group",
                "total_invoices",
                "display_sales_amount",
                "active_sales_share_pct",
                "ads_user_count",
                "valid_ads_user_count",
                "anomaly_ads_user_count",
                "active_ads_share_pct",
                conv_col,
            ]
        ],
        width="stretch",
        hide_index=True,
        column_config={
            "coverage_scope": "Cakupan",
            "gender": "Gender",
            "age_group": "Usia",
            "total_invoices": st.column_config.NumberColumn("Faktur", format="%d"),
            "display_sales_amount": st.column_config.NumberColumn(f"Omzet ({currency})", format="%.2f"),
            "active_sales_share_pct": st.column_config.NumberColumn("Omzet (%)", format="%.2f%%"),
            "ads_user_count": st.column_config.NumberColumn("User All", format="%d"),
            "valid_ads_user_count": st.column_config.NumberColumn("Valid", format="%d"),
            "anomaly_ads_user_count": st.column_config.NumberColumn("Anomali", format="%d"),
            "active_ads_share_pct": st.column_config.NumberColumn("Ads (%)", format="%.2f%%"),
            conv_col: st.column_config.NumberColumn("Konv (%)", format="%.2f%%"),
        },
    )
    ui.render_csv_download(
        export_seg,
        filename="pacifica_segmen_lintas_kanal.csv",
        label="Unduh Ringkasan Segmen Lintas Kanal (CSV)",
        key="dl_cross_channel_csv",
    )
