-- ============================================================================
-- sql/validation/data_quality.sql
-- Diagnostik kualitas data pada schema clean, dw, dan mart.
-- ============================================================================

-- 1. Distribusi quality_flag pada dw.fact_marketing_engagement
SELECT
    quality_flag,
    COUNT(*) AS user_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_share
FROM dw.fact_marketing_engagement
GROUP BY quality_flag
ORDER BY user_count DESC;

-- 2. Distribusi hari libur pada dw.fact_daily_sales per holiday_status & day_category
SELECT
    dt.holiday_status,
    dt.day_category,
    COUNT(DISTINCT fds.date_key) AS distinct_days,
    SUM(fds.total_invoices)      AS total_invoices,
    SUM(fds.total_sales_amount)  AS total_sales_amount
FROM dw.fact_daily_sales AS fds
INNER JOIN dw.dim_day_type AS dt
    ON fds.day_type_key = dt.day_type_key
GROUP BY dt.holiday_status, dt.day_category
ORDER BY dt.holiday_status, dt.day_category;

-- 3. Daftar 5 kombinasi tanggal x kategori tanpa transaksi (zero-filled rows)
SELECT
    dd.full_date,
    pc.category_name,
    fds.total_invoices,
    fds.total_quantity,
    fds.total_sales_amount
FROM dw.fact_daily_sales AS fds
INNER JOIN dw.dim_date AS dd
    ON fds.date_key = dd.date_key
INNER JOIN dw.dim_product_category AS pc
    ON fds.product_category_key = pc.product_category_key
WHERE fds.total_invoices = 0
ORDER BY dd.full_date, pc.category_name;

-- 4. Ringkasan segmen lintas kanal pada mart.v_cross_channel_segment
SELECT
    coverage_scope,
    gender,
    age_group,
    total_invoices,
    total_sales_amount,
    ads_user_count,
    valid_ads_user_count,
    anomaly_ads_user_count
FROM mart.v_cross_channel_segment
ORDER BY coverage_scope, gender, age_group;
