-- ============================================================================
-- 30_dw.sql
-- Kimball Galaxy Schema pada schema dw:
--   6 Tabel Dimensi: dim_date, dim_demography, dim_product_category,
--                    dim_payment_method, dim_day_type, dim_engagement_level
--   3 Tabel Fakta  : fact_sales, fact_daily_sales, fact_marketing_engagement
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. DIMENSI (6 TABEL)
-- ----------------------------------------------------------------------------

-- Catatan Desain: holiday_name berada di dim_date; holiday_status berada di dim_day_type (tidak diduplikasi).
CREATE TABLE IF NOT EXISTS dw.dim_date (
    date_key     INT PRIMARY KEY, -- format YYYYMMDD (mis. 20210101)
    full_date    DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL CHECK (year BETWEEN 2000 AND 2100),
    quarter      SMALLINT NOT NULL CHECK (quarter BETWEEN 1 AND 4),
    month        SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
    month_name   VARCHAR(15) NOT NULL,
    day          SMALLINT NOT NULL CHECK (day BETWEEN 1 AND 31),
    day_of_week  SMALLINT NOT NULL CHECK (day_of_week BETWEEN 1 AND 7), -- ISO: 1=Monday .. 7=Sunday
    day_name     VARCHAR(15) NOT NULL,
    is_weekend   BOOLEAN NOT NULL,
    holiday_name VARCHAR(150) NULL
);

-- Conformed Dimension (penghubung agregat penjualan & iklan; tepat 16 baris)
CREATE TABLE IF NOT EXISTS dw.dim_demography (
    demography_key SERIAL PRIMARY KEY,
    gender         VARCHAR(20) NOT NULL CHECK (gender IN ('Female', 'Male')),
    age_group      VARCHAR(20) NOT NULL CHECK (age_group IN ('18-24', '25-34', '35-44', '45-54', '55-64', '65-69', '70+', 'Unknown')),
    coverage_scope VARCHAR(20) NOT NULL CHECK (coverage_scope IN ('Sales and Ads', 'Sales only', 'Ads only')),
    CONSTRAINT uq_dim_demography UNIQUE (gender, age_group)
);

CREATE TABLE IF NOT EXISTS dw.dim_product_category (
    product_category_key SERIAL PRIMARY KEY,
    category_name        VARCHAR(50) NOT NULL UNIQUE,
    reference_unit_price NUMERIC(12, 2) NOT NULL CHECK (reference_unit_price > 0)
);

CREATE TABLE IF NOT EXISTS dw.dim_payment_method (
    payment_method_key  SERIAL PRIMARY KEY,
    payment_method_name VARCHAR(30) NOT NULL UNIQUE CHECK (payment_method_name IN ('Cash', 'Credit Card', 'Debit Card'))
);

-- Junk Dimension turunan hari libur & akhir pekan (<= 10 baris)
CREATE TABLE IF NOT EXISTS dw.dim_day_type (
    day_type_key   SERIAL PRIMARY KEY,
    holiday_status VARCHAR(30) NOT NULL CHECK (holiday_status IN ('National Holiday', 'California Holiday', 'Observance', 'Non-Holiday', 'Unknown')),
    day_category   VARCHAR(15) NOT NULL CHECK (day_category IN ('Weekday', 'Weekend')),
    CONSTRAINT uq_dim_day_type UNIQUE (holiday_status, day_category)
);

-- Band Dimension turunan tingkat interaksi iklan (tepat 12 baris)
CREATE TABLE IF NOT EXISTS dw.dim_engagement_level (
    engagement_level_key SERIAL PRIMARY KEY,
    view_band            VARCHAR(15) NOT NULL CHECK (view_band IN ('0-5', '6-10', '11-15', '16-20')),
    click_band           VARCHAR(15) NOT NULL CHECK (click_band IN ('0-1', '2-3', '4-5')),
    level_label          VARCHAR(50) NOT NULL,
    CONSTRAINT uq_dim_engagement_level UNIQUE (view_band, click_band)
);

-- ----------------------------------------------------------------------------
-- 2. FAKTA (3 TABEL)
-- ----------------------------------------------------------------------------

-- Grain: 1 baris per faktur penjualan (target: 99.457 baris)
CREATE TABLE IF NOT EXISTS dw.fact_sales (
    sales_key            BIGSERIAL PRIMARY KEY,
    date_key             INT NOT NULL REFERENCES dw.dim_date (date_key),
    demography_key       INT NOT NULL REFERENCES dw.dim_demography (demography_key),
    product_category_key INT NOT NULL REFERENCES dw.dim_product_category (product_category_key),
    payment_method_key   INT NOT NULL REFERENCES dw.dim_payment_method (payment_method_key),
    day_type_key         INT NOT NULL REFERENCES dw.dim_day_type (day_type_key),
    invoice_no           VARCHAR(30) NOT NULL UNIQUE, -- degenerate dimension
    customer_id          VARCHAR(30) NOT NULL UNIQUE, -- audit trail (customer_id != user_id iklan)
    quantity             SMALLINT NOT NULL CHECK (quantity > 0),
    sales_amount         NUMERIC(12, 2) NOT NULL CHECK (sales_amount > 0), -- sales_amount = price (JANGAN dikali quantity)
    unit_price           NUMERIC(12, 2) NOT NULL CHECK (unit_price > 0)    -- unit_price = price / quantity
);

-- Grain: 1 baris per tanggal per kategori produk, dense / zero-filled (target: 6.376 baris = 797 x 8)
CREATE TABLE IF NOT EXISTS dw.fact_daily_sales (
    daily_sales_key      BIGSERIAL PRIMARY KEY,
    date_key             INT NOT NULL REFERENCES dw.dim_date (date_key),
    product_category_key INT NOT NULL REFERENCES dw.dim_product_category (product_category_key),
    day_type_key         INT NOT NULL REFERENCES dw.dim_day_type (day_type_key),
    total_invoices       INT NOT NULL DEFAULT 0 CHECK (total_invoices >= 0),
    total_quantity       INT NOT NULL DEFAULT 0 CHECK (total_quantity >= 0),
    total_sales_amount   NUMERIC(14, 2) NOT NULL DEFAULT 0.00 CHECK (total_sales_amount >= 0),
    CONSTRAINT uq_fact_daily_sales_date_cat UNIQUE (date_key, product_category_key)
);

-- Grain: 1 baris per pengguna iklan sintetis tanpa date_key (target: 10.000 baris)
CREATE TABLE IF NOT EXISTS dw.fact_marketing_engagement (
    engagement_key           BIGSERIAL PRIMARY KEY,
    demography_key           INT NOT NULL REFERENCES dw.dim_demography (demography_key),
    engagement_level_key     INT NOT NULL REFERENCES dw.dim_engagement_level (engagement_level_key),
    user_id                  INT NOT NULL UNIQUE, -- audit trail (user_id != customer_id penjualan)
    ad_views_per_day         SMALLINT NOT NULL CHECK (ad_views_per_day BETWEEN 0 AND 20),
    ad_clicks_per_day        SMALLINT NOT NULL CHECK (ad_clicks_per_day BETWEEN 0 AND 5),
    purchase_conversion_rate NUMERIC(6, 2) NOT NULL CHECK (purchase_conversion_rate BETWEEN 0 AND 100), -- ukuran non-aditif
    quality_flag             VARCHAR(100) NOT NULL DEFAULT 'VALID'
);

-- ----------------------------------------------------------------------------
-- 3. B-TREE INDEXES PADA FOREIGN KEYS TABEL FAKTA
-- ----------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_fact_sales_date_key             ON dw.fact_sales (date_key);
CREATE INDEX IF NOT EXISTS idx_fact_sales_demography_key       ON dw.fact_sales (demography_key);
CREATE INDEX IF NOT EXISTS idx_fact_sales_product_category_key ON dw.fact_sales (product_category_key);
CREATE INDEX IF NOT EXISTS idx_fact_sales_payment_method_key   ON dw.fact_sales (payment_method_key);
CREATE INDEX IF NOT EXISTS idx_fact_sales_day_type_key         ON dw.fact_sales (day_type_key);

CREATE INDEX IF NOT EXISTS idx_fact_daily_sales_date_key             ON dw.fact_daily_sales (date_key);
CREATE INDEX IF NOT EXISTS idx_fact_daily_sales_product_category_key ON dw.fact_daily_sales (product_category_key);
CREATE INDEX IF NOT EXISTS idx_fact_daily_sales_day_type_key         ON dw.fact_daily_sales (day_type_key);

CREATE INDEX IF NOT EXISTS idx_fact_mkt_demography_key       ON dw.fact_marketing_engagement (demography_key);
CREATE INDEX IF NOT EXISTS idx_fact_mkt_engagement_level_key ON dw.fact_marketing_engagement (engagement_level_key);
CREATE INDEX IF NOT EXISTS idx_fact_mkt_quality_flag         ON dw.fact_marketing_engagement (quality_flag);
