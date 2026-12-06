-- ============================================================================
-- 10_raw.sql
-- Tabel staging pada schema raw (seluruh kolom sumber bertipe TEXT
-- ditambah atribut audit trail _source_file dan _loaded_at).
-- ============================================================================

CREATE TABLE IF NOT EXISTS raw.stg_sales_raw (
    raw_sales_id  BIGSERIAL PRIMARY KEY,
    invoice_no    TEXT,
    customer_id   TEXT,
    category      TEXT,
    quantity      TEXT,
    invoice_date  TEXT, -- hasil rename dari kolom Excel "invoice date"
    price         TEXT,
    shopping_mall TEXT,
    _source_file  TEXT NOT NULL,
    _loaded_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw.stg_customer_raw (
    raw_customer_id BIGSERIAL PRIMARY KEY,
    customer_id     TEXT,
    gender          TEXT,
    age             TEXT,
    payment_method  TEXT,
    _source_file    TEXT NOT NULL,
    _loaded_at      TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw.stg_ads_raw (
    raw_ads_id                  BIGSERIAL PRIMARY KEY,
    user_id                     TEXT,
    age                         TEXT,
    gender                      TEXT,
    income_level                TEXT,
    product_category_preference TEXT,
    preferred_payment_method    TEXT,
    monthly_spend               TEXT,
    average_order_value         TEXT,
    weekend_shopper             TEXT,
    ad_views_per_day            TEXT,
    ad_clicks_per_day           TEXT,
    purchase_conversion_rate    TEXT,
    last_purchase_date          TEXT,
    _source_file                TEXT NOT NULL,
    _loaded_at                  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS raw.stg_public_holidays (
    raw_holiday_id BIGSERIAL PRIMARY KEY,
    date           TEXT,
    local_name     TEXT,
    holiday_name   TEXT,
    country_code   TEXT,
    fixed          TEXT,
    is_global      TEXT,
    counties       TEXT,
    launch_year    TEXT,
    types          TEXT,
    raw_payload    TEXT,
    _source_file   TEXT NOT NULL,
    _loaded_at     TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
