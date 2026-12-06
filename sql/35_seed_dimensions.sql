-- ============================================================================
-- 35_seed_dimensions.sql
-- Seed idempotent untuk dimensi konseptual/turunan:
--   1. dw.dim_demography       : tepat 16 baris (2 gender x 8 age_group)
--   2. dw.dim_engagement_level : tepat 12 baris (4 view_band x 3 click_band)
--   3. dw.dim_day_type         : tepat 10 baris (5 holiday_status x 2 day_category)
-- ============================================================================

-- 1. DIM_DEMOGRAPHY (16 baris: 12 Sales and Ads, 2 Sales only, 2 Ads only)
INSERT INTO dw.dim_demography (gender, age_group, coverage_scope)
VALUES
    ('Female', '18-24',   'Sales and Ads'),
    ('Female', '25-34',   'Sales and Ads'),
    ('Female', '35-44',   'Sales and Ads'),
    ('Female', '45-54',   'Sales and Ads'),
    ('Female', '55-64',   'Sales and Ads'),
    ('Female', '65-69',   'Sales and Ads'),
    ('Female', '70+',     'Ads only'),
    ('Female', 'Unknown', 'Sales only'),
    ('Male',   '18-24',   'Sales and Ads'),
    ('Male',   '25-34',   'Sales and Ads'),
    ('Male',   '35-44',   'Sales and Ads'),
    ('Male',   '45-54',   'Sales and Ads'),
    ('Male',   '55-64',   'Sales and Ads'),
    ('Male',   '65-69',   'Sales and Ads'),
    ('Male',   '70+',     'Ads only'),
    ('Male',   'Unknown', 'Sales only')
ON CONFLICT (gender, age_group)
DO UPDATE SET coverage_scope = EXCLUDED.coverage_scope;

-- 2. DIM_ENGAGEMENT_LEVEL (12 baris: 4 view_band x 3 click_band)
INSERT INTO dw.dim_engagement_level (view_band, click_band, level_label)
VALUES
    ('0-5',   '0-1', 'Low Views - Low Clicks'),
    ('0-5',   '2-3', 'Low Views - Medium Clicks'),
    ('0-5',   '4-5', 'Low Views - High Clicks'),
    ('6-10',  '0-1', 'Moderate Views - Low Clicks'),
    ('6-10',  '2-3', 'Moderate Views - Medium Clicks'),
    ('6-10',  '4-5', 'Moderate Views - High Clicks'),
    ('11-15', '0-1', 'High Views - Low Clicks'),
    ('11-15', '2-3', 'High Views - Medium Clicks'),
    ('11-15', '4-5', 'High Views - High Clicks'),
    ('16-20', '0-1', 'Very High Views - Low Clicks'),
    ('16-20', '2-3', 'Very High Views - Medium Clicks'),
    ('16-20', '4-5', 'Very High Views - High Clicks')
ON CONFLICT (view_band, click_band)
DO UPDATE SET level_label = EXCLUDED.level_label;

-- 3. DIM_DAY_TYPE (10 baris <= 10: 5 holiday_status x 2 day_category)
INSERT INTO dw.dim_day_type (holiday_status, day_category)
VALUES
    ('National Holiday',   'Weekday'),
    ('National Holiday',   'Weekend'),
    ('California Holiday', 'Weekday'),
    ('California Holiday', 'Weekend'),
    ('Observance',         'Weekday'),
    ('Observance',         'Weekend'),
    ('Non-Holiday',        'Weekday'),
    ('Non-Holiday',        'Weekend'),
    ('Unknown',            'Weekday'),
    ('Unknown',            'Weekend')
ON CONFLICT (holiday_status, day_category)
DO NOTHING;
