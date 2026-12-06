-- ============================================================================
-- 20_clean.sql
-- Tabel data bersih tervalidasi, karantina baris gagal (schema clean),
-- serta log eksekusi pipeline ETL (schema audit).
-- ============================================================================

CREATE TABLE IF NOT EXISTS clean.clean_sales (
    invoice_no          VARCHAR(30) PRIMARY KEY,
    customer_id         VARCHAR(30) NOT NULL UNIQUE,
    invoice_date        DATE NOT NULL,
    category_name       VARCHAR(50) NOT NULL,
    quantity            SMALLINT NOT NULL CHECK (quantity > 0),
    sales_amount        NUMERIC(12, 2) NOT NULL CHECK (sales_amount > 0), -- sales_amount = price (JANGAN dikali quantity)
    unit_price          NUMERIC(12, 2) NOT NULL CHECK (unit_price > 0),   -- unit_price = price / quantity
    gender              VARCHAR(20) NOT NULL CHECK (gender IN ('Female', 'Male')),
    age                 SMALLINT NULL CHECK (age IS NULL OR (age BETWEEN 18 AND 120)),
    age_group           VARCHAR(20) NOT NULL,
    payment_method_name VARCHAR(30) NOT NULL CHECK (payment_method_name IN ('Cash', 'Credit Card', 'Debit Card')),
    shopping_mall       VARCHAR(60) NOT NULL DEFAULT 'Golden Bay Galleria',
    holiday_name        VARCHAR(150) NULL,
    holiday_status      VARCHAR(30) NOT NULL CHECK (holiday_status IN ('National Holiday', 'California Holiday', 'Observance', 'Non-Holiday', 'Unknown')),
    day_category        VARCHAR(15) NOT NULL CHECK (day_category IN ('Weekday', 'Weekend')),
    _cleaned_at         TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clean.clean_ads (
    user_id                  INT PRIMARY KEY,
    age                      SMALLINT NOT NULL CHECK (age BETWEEN 18 AND 120),
    age_group                VARCHAR(20) NOT NULL,
    gender                   VARCHAR(20) NOT NULL CHECK (gender IN ('Female', 'Male')),
    ad_views_per_day         SMALLINT NOT NULL CHECK (ad_views_per_day BETWEEN 0 AND 20),
    ad_clicks_per_day        SMALLINT NOT NULL CHECK (ad_clicks_per_day BETWEEN 0 AND 5),
    purchase_conversion_rate NUMERIC(6, 2) NOT NULL CHECK (purchase_conversion_rate BETWEEN 0 AND 100),
    view_band                VARCHAR(15) NOT NULL,
    click_band               VARCHAR(15) NOT NULL,
    quality_flag             VARCHAR(100) NOT NULL DEFAULT 'VALID',
    _cleaned_at              TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS clean.clean_holidays (
    holiday_id     SERIAL PRIMARY KEY,
    holiday_date   DATE NOT NULL,
    holiday_name   VARCHAR(150) NOT NULL,
    local_name     VARCHAR(150) NULL,
    holiday_status VARCHAR(30) NOT NULL CHECK (holiday_status IN ('National Holiday', 'California Holiday', 'Observance')),
    is_global      BOOLEAN NOT NULL,
    counties       TEXT NULL,
    types          TEXT NULL,
    _cleaned_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_clean_holidays_date_name UNIQUE (holiday_date, holiday_name)
);

CREATE TABLE IF NOT EXISTS clean.rejected_records (
    rejected_id       BIGSERIAL PRIMARY KEY,
    run_id            VARCHAR(64) NULL,
    source_table      VARCHAR(64) NOT NULL,
    record_identifier VARCHAR(100) NULL,
    rule_code         VARCHAR(20) NOT NULL,
    rejection_reason  TEXT NOT NULL,
    raw_record        JSONB NOT NULL,
    rejected_at       TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit.etl_run_log (
    log_id        BIGSERIAL PRIMARY KEY,
    run_id        VARCHAR(64) NOT NULL,
    dag_id        VARCHAR(100) NOT NULL DEFAULT 'standalone_etl',
    task_name     VARCHAR(100) NOT NULL,
    started_at    TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at   TIMESTAMPTZ NULL,
    status        VARCHAR(20) NOT NULL CHECK (status IN ('RUNNING', 'SUCCESS', 'FAILED')),
    rows_read     INT NOT NULL DEFAULT 0,
    rows_loaded   INT NOT NULL DEFAULT 0,
    rows_rejected INT NOT NULL DEFAULT 0,
    error_message TEXT NULL
);
