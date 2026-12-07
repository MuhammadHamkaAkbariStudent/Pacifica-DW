-- ============================================================================
-- 40_mart.sql
-- 4 SQL Views analitis pada schema mart (security_invoker = false agar
-- dieksekusi dengan hak pemilik view role_dba sehingga role_bi_viewer dapat
-- membaca mart.* tanpa diberi akses ke dw.*).
-- ============================================================================

-- 1. mart.v_sales_performance
-- Detail penjualan dari FACT_SALES bergabung ke 5 dimensi terkait.
CREATE OR REPLACE VIEW mart.v_sales_performance
WITH (security_invoker = false)
AS
SELECT
    fs.sales_key,
    fs.invoice_no,
    fs.customer_id,
    dd.date_key,
    dd.full_date,
    dd.year,
    dd.quarter,
    dd.month,
    dd.month_name,
    dd.day,
    dd.day_of_week,
    dd.day_name,
    dd.is_weekend,
    dd.holiday_name,
    dt.day_type_key,
    dt.holiday_status,
    dt.day_category,
    dm.demography_key,
    dm.gender,
    dm.age_group,
    dm.coverage_scope,
    pc.product_category_key,
    pc.category_name,
    pc.reference_unit_price,
    pm.payment_method_key,
    pm.payment_method_name,
    fs.quantity,
    fs.sales_amount,
    fs.unit_price,
    'Golden Bay Galleria'::VARCHAR(60) AS shopping_mall
FROM dw.fact_sales AS fs
INNER JOIN dw.dim_date AS dd
    ON fs.date_key = dd.date_key
INNER JOIN dw.dim_demography AS dm
    ON fs.demography_key = dm.demography_key
INNER JOIN dw.dim_product_category AS pc
    ON fs.product_category_key = pc.product_category_key
INNER JOIN dw.dim_payment_method AS pm
    ON fs.payment_method_key = pm.payment_method_key
INNER JOIN dw.dim_day_type AS dt
    ON fs.day_type_key = dt.day_type_key;

-- 2. mart.v_holiday_sales
-- Ringkasan harian zero-filled (6.376 baris) dari FACT_DAILY_SALES + DIM_DATE +
-- DIM_DAY_TYPE + DIM_PRODUCT_CATEGORY untuk perhitungan rata-rata per hari yang akurat.
CREATE OR REPLACE VIEW mart.v_holiday_sales
WITH (security_invoker = false)
AS
SELECT
    fds.daily_sales_key,
    dd.date_key,
    dd.full_date,
    dd.year,
    dd.quarter,
    dd.month,
    dd.month_name,
    dd.day,
    dd.day_of_week,
    dd.day_name,
    dd.is_weekend,
    dd.holiday_name,
    dt.day_type_key,
    dt.holiday_status,
    dt.day_category,
    pc.product_category_key,
    pc.category_name,
    pc.reference_unit_price,
    fds.total_invoices,
    fds.total_quantity,
    fds.total_sales_amount
FROM dw.fact_daily_sales AS fds
INNER JOIN dw.dim_date AS dd
    ON fds.date_key = dd.date_key
INNER JOIN dw.dim_day_type AS dt
    ON fds.day_type_key = dt.day_type_key
INNER JOIN dw.dim_product_category AS pc
    ON fds.product_category_key = pc.product_category_key;

-- 3. mart.v_cross_channel_segment
-- ATURAN KERAS: DILARANG join langsung baris FACT_SALES dan FACT_MARKETING_ENGAGEMENT.
-- Masing-masing fakta diagregasi terpisah per demography_key pada CTE terlebih dahulu,
-- lalu digabungkan melalui Conformed Dimension DIM_DEMOGRAPHY.
CREATE OR REPLACE VIEW mart.v_cross_channel_segment
WITH (security_invoker = false)
AS
WITH sales_agg AS (
    SELECT
        fs.demography_key,
        COUNT(*)::BIGINT                       AS total_invoices,
        COALESCE(SUM(fs.quantity), 0)::BIGINT  AS total_quantity,
        COALESCE(SUM(fs.sales_amount), 0.00)   AS total_sales_amount,
        ROUND(AVG(fs.sales_amount), 2)         AS avg_invoice_amount
    FROM dw.fact_sales AS fs
    GROUP BY fs.demography_key
),
ads_agg AS (
    SELECT
        fme.demography_key,
        COUNT(*)::BIGINT                                                          AS ads_user_count,
        COUNT(*) FILTER (WHERE fme.quality_flag = 'VALID')::BIGINT                AS valid_ads_user_count,
        COUNT(*) FILTER (WHERE fme.quality_flag <> 'VALID')::BIGINT               AS anomaly_ads_user_count,
        ROUND(AVG(fme.ad_views_per_day), 2)                                       AS avg_views_per_day,
        ROUND(AVG(fme.ad_clicks_per_day), 2)                                      AS avg_clicks_per_day,
        ROUND(AVG(fme.purchase_conversion_rate), 2)                               AS avg_conversion_rate,
        ROUND(AVG(fme.ad_views_per_day) FILTER (WHERE fme.quality_flag = 'VALID'), 2)         AS valid_avg_views_per_day,
        ROUND(AVG(fme.ad_clicks_per_day) FILTER (WHERE fme.quality_flag = 'VALID'), 2)        AS valid_avg_clicks_per_day,
        ROUND(AVG(fme.purchase_conversion_rate) FILTER (WHERE fme.quality_flag = 'VALID'), 2) AS valid_avg_conversion_rate
    FROM dw.fact_marketing_engagement AS fme
    GROUP BY fme.demography_key
)
SELECT
    dm.demography_key,
    dm.gender,
    dm.age_group,
    dm.coverage_scope,
    COALESCE(sa.total_invoices, 0)         AS total_invoices,
    COALESCE(sa.total_quantity, 0)         AS total_quantity,
    COALESCE(sa.total_sales_amount, 0.00)  AS total_sales_amount,
    sa.avg_invoice_amount,
    ROUND(
        100.0 * COALESCE(sa.total_sales_amount, 0.00)
        / NULLIF(SUM(COALESCE(sa.total_sales_amount, 0.00)) OVER (), 0),
        2
    )                                      AS sales_amount_share_pct,
    ROUND(
        100.0 * COALESCE(sa.total_invoices, 0)
        / NULLIF(SUM(COALESCE(sa.total_invoices, 0)) OVER (), 0),
        2
    )                                      AS sales_invoice_share_pct,
    COALESCE(aa.ads_user_count, 0)         AS ads_user_count,
    COALESCE(aa.valid_ads_user_count, 0)   AS valid_ads_user_count,
    COALESCE(aa.anomaly_ads_user_count, 0) AS anomaly_ads_user_count,
    ROUND(
        100.0 * COALESCE(aa.ads_user_count, 0)
        / NULLIF(SUM(COALESCE(aa.ads_user_count, 0)) OVER (), 0),
        2
    )                                      AS ads_audience_share_pct,
    ROUND(
        100.0 * COALESCE(aa.valid_ads_user_count, 0)
        / NULLIF(SUM(COALESCE(aa.valid_ads_user_count, 0)) OVER (), 0),
        2
    )                                      AS valid_ads_audience_share_pct,
    aa.avg_views_per_day,
    aa.avg_clicks_per_day,
    aa.avg_conversion_rate,
    aa.valid_avg_views_per_day,
    aa.valid_avg_clicks_per_day,
    aa.valid_avg_conversion_rate
FROM dw.dim_demography AS dm
LEFT JOIN sales_agg AS sa
    ON dm.demography_key = sa.demography_key
LEFT JOIN ads_agg AS aa
    ON dm.demography_key = aa.demography_key;

-- 4. mart.v_marketing_engagement_summary
-- Ringkasan distribusi audiens iklan sintetis per DIM_DEMOGRAPHY x DIM_ENGAGEMENT_LEVEL x quality_flag
-- (murni kanal iklan tanpa join ke penjualan) agar Halaman 3 dapat menyajikan matriks 12 pita
-- engagement dan rincian 4 quality_flag 100% dari schema mart melalui role_bi_viewer.
CREATE OR REPLACE VIEW mart.v_marketing_engagement_summary
WITH (security_invoker = false)
AS
SELECT
    dm.demography_key,
    dm.gender,
    dm.age_group,
    dm.coverage_scope,
    el.engagement_level_key,
    el.view_band,
    el.click_band,
    el.level_label,
    fme.quality_flag,
    COUNT(*)::BIGINT                                       AS ads_user_count,
    SUM(fme.ad_views_per_day)::BIGINT                      AS sum_views_for_avg,
    SUM(fme.ad_clicks_per_day)::BIGINT                     AS sum_clicks_for_avg,
    SUM(fme.purchase_conversion_rate)::NUMERIC(14, 2)      AS sum_conversion_for_weighted_avg,
    ROUND(AVG(fme.ad_views_per_day), 2)                    AS avg_views_per_day,
    ROUND(AVG(fme.ad_clicks_per_day), 2)                   AS avg_clicks_per_day,
    ROUND(AVG(fme.purchase_conversion_rate), 2)            AS avg_conversion_rate
FROM dw.fact_marketing_engagement AS fme
INNER JOIN dw.dim_demography AS dm
    ON fme.demography_key = dm.demography_key
INNER JOIN dw.dim_engagement_level AS el
    ON fme.engagement_level_key = el.engagement_level_key
GROUP BY
    dm.demography_key,
    dm.gender,
    dm.age_group,
    dm.coverage_scope,
    el.engagement_level_key,
    el.view_band,
    el.click_band,
    el.level_label,
    fme.quality_flag;
