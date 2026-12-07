-- ============================================================================
-- sql/validation/reconciliation.sql
-- Pemeriksaan rekonsiliasi formal lintas raw -> clean -> dw -> mart.
-- Seluruh baris WAJIB menghasilkan status = 'PASS' dan diff_value = '0' / '0.00'.
-- ============================================================================

WITH metrics AS (
    SELECT
        (SELECT COUNT(*) FROM raw.stg_sales_raw)                                             AS raw_sales_rows,
        (SELECT COALESCE(SUM(TRIM(price)::NUMERIC(14, 2)), 0.00) FROM raw.stg_sales_raw)     AS raw_sales_amt,
        (SELECT COUNT(*) FROM clean.clean_sales)                                             AS clean_sales_rows,
        (SELECT COALESCE(SUM(sales_amount), 0.00) FROM clean.clean_sales)                    AS clean_sales_amt,
        (SELECT COUNT(*) FROM dw.fact_sales)                                                 AS dw_sales_rows,
        (SELECT COALESCE(SUM(sales_amount), 0.00) FROM dw.fact_sales)                        AS dw_sales_amt,
        (SELECT COUNT(*) FROM dw.fact_daily_sales)                                           AS dw_daily_rows,
        (SELECT COUNT(*) FILTER (WHERE total_invoices = 0 AND total_sales_amount = 0)
         FROM dw.fact_daily_sales)                                                           AS dw_daily_zero_rows,
        (SELECT COALESCE(SUM(total_invoices), 0) FROM dw.fact_daily_sales)                   AS dw_daily_inv_sum,
        (SELECT COALESCE(SUM(total_sales_amount), 0.00) FROM dw.fact_daily_sales)            AS dw_daily_amt_sum,
        (SELECT COUNT(*) FROM raw.stg_ads_raw)                                               AS raw_ads_rows,
        (SELECT COUNT(*) FROM clean.clean_ads)                                               AS clean_ads_rows,
        (SELECT COUNT(*) FROM dw.fact_marketing_engagement)                                  AS dw_ads_rows,
        (SELECT COUNT(*) FILTER (WHERE quality_flag <> 'VALID')
         FROM dw.fact_marketing_engagement)                                                  AS dw_ads_anomaly_rows,
        (SELECT COUNT(*) FROM clean.rejected_records)                                        AS rejected_rows,
        (SELECT COUNT(*) FROM dw.dim_date)                                                   AS dim_date_rows,
        (SELECT MIN(full_date) FROM dw.dim_date)                                             AS dim_date_min,
        (SELECT MAX(full_date) FROM dw.dim_date)                                             AS dim_date_max,
        (SELECT COUNT(*) FROM dw.dim_demography)                                             AS dim_demo_rows,
        (SELECT COUNT(*) FROM dw.dim_product_category)                                       AS dim_cat_rows,
        (SELECT COUNT(*) FROM dw.dim_payment_method)                                         AS dim_pay_rows,
        (SELECT COUNT(*) FROM dw.dim_engagement_level)                                       AS dim_eng_rows,
        (SELECT COUNT(*) FROM dw.dim_day_type)                                               AS dim_day_rows,
        (SELECT COUNT(*) FROM mart.v_sales_performance)                                      AS mart_sales_rows,
        (SELECT COALESCE(SUM(sales_amount), 0.00) FROM mart.v_sales_performance)             AS mart_sales_amt,
        (SELECT COUNT(*) FROM mart.v_holiday_sales)                                          AS mart_holiday_rows,
        (SELECT COALESCE(SUM(total_sales_amount), 0.00) FROM mart.v_holiday_sales)           AS mart_holiday_amt,
        (SELECT COUNT(*) FROM mart.v_cross_channel_segment)                                  AS mart_seg_rows,
        (SELECT COALESCE(SUM(total_sales_amount), 0.00) FROM mart.v_cross_channel_segment)   AS mart_seg_sales_amt,
        (SELECT COALESCE(SUM(ads_user_count), 0) FROM mart.v_cross_channel_segment)          AS mart_seg_ads_rows,
        (SELECT COALESCE(SUM(ads_user_count), 0) FROM mart.v_marketing_engagement_summary)   AS mart_eng_ads_rows
)
SELECT check_id, check_name, expected_value, actual_value, diff_value, status
FROM (
    SELECT 1 AS check_id,
           'dw.fact_sales row count vs target & raw' AS check_name,
           '99457' AS expected_value,
           dw_sales_rows::TEXT AS actual_value,
           (dw_sales_rows - raw_sales_rows)::TEXT AS diff_value,
           CASE WHEN dw_sales_rows = 99457 AND clean_sales_rows = 99457 AND raw_sales_rows = 99457
                THEN 'PASS' ELSE 'FAIL' END AS status
    FROM metrics

    UNION ALL
    SELECT 2,
           'dw.fact_sales SUM(sales_amount) vs target & raw',
           '68551365.91',
           dw_sales_amt::TEXT,
           (dw_sales_amt - raw_sales_amt)::TEXT,
           CASE WHEN dw_sales_amt = 68551365.91 AND clean_sales_amt = 68551365.91 AND raw_sales_amt = 68551365.91
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 3,
           'dw.fact_daily_sales dense row count (797 x 8) & 5 zero rows',
           '6376 (zeros=5)',
           dw_daily_rows || ' (zeros=' || dw_daily_zero_rows || ')',
           (dw_daily_rows - 6376)::TEXT,
           CASE WHEN dw_daily_rows = 6376 AND dw_daily_zero_rows = 5 THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 4,
           'dw.fact_daily_sales SUM(total_invoices) & SUM(total_sales_amount)',
           '99457 | 68551365.91',
           dw_daily_inv_sum || ' | ' || dw_daily_amt_sum,
           (dw_daily_amt_sum - dw_sales_amt)::TEXT,
           CASE WHEN dw_daily_inv_sum = 99457 AND dw_daily_amt_sum = 68551365.91
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 5,
           'dw.fact_marketing_engagement row count vs raw & anomalies retained',
           '10000 (anomalies>0)',
           dw_ads_rows || ' (anomalies=' || dw_ads_anomaly_rows || ')',
           (dw_ads_rows - raw_ads_rows)::TEXT,
           CASE WHEN dw_ads_rows = 10000 AND clean_ads_rows = 10000 AND raw_ads_rows = 10000 AND dw_ads_anomaly_rows > 0
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 6,
           'dw.dim_date row count & continuous range',
           '797 (2021-01-01..2023-03-08)',
           dim_date_rows || ' (' || dim_date_min || '..' || dim_date_max || ')',
           (dim_date_rows - 797)::TEXT,
           CASE WHEN dim_date_rows = 797 AND dim_date_min = DATE '2021-01-01' AND dim_date_max = DATE '2023-03-08'
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 7,
           'Dimension row counts (demography=16, category=8, payment=3, engagement=12, day_type<=10)',
           '16|8|3|12|<=10',
           dim_demo_rows || '|' || dim_cat_rows || '|' || dim_pay_rows || '|' || dim_eng_rows || '|' || dim_day_rows,
           '0',
           CASE WHEN dim_demo_rows = 16 AND dim_cat_rows = 8 AND dim_pay_rows = 3
                     AND dim_eng_rows = 12 AND dim_day_rows BETWEEN 1 AND 10
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 8,
           'clean.rejected_records count for clean initial dataset',
           '0',
           rejected_rows::TEXT,
           rejected_rows::TEXT,
           CASE WHEN rejected_rows = 0 THEN 'PASS' ELSE 'FAIL' END
    FROM metrics

    UNION ALL
    SELECT 9,
           'mart views reconciliation (v_sales_performance, v_holiday_sales, v_cross_channel_segment, v_marketing_engagement_summary)',
           '99457 | 6376 | 16 | 68551365.91 | 10000 | 10000',
           mart_sales_rows || ' | ' || mart_holiday_rows || ' | ' || mart_seg_rows || ' | ' || mart_sales_amt || ' | ' || mart_seg_ads_rows || ' | ' || mart_eng_ads_rows,
           (mart_sales_amt - dw_sales_amt)::TEXT,
           CASE WHEN mart_sales_rows = 99457 AND mart_sales_amt = 68551365.91
                     AND mart_holiday_rows = 6376 AND mart_holiday_amt = 68551365.91
                     AND mart_seg_rows = 16 AND mart_seg_sales_amt = 68551365.91
                     AND mart_seg_ads_rows = 10000 AND mart_eng_ads_rows = 10000
                THEN 'PASS' ELSE 'FAIL' END
    FROM metrics
) AS checks
ORDER BY check_id;
