# Kamus Data (*Data Dictionary*) — Pacifica Retail Data Warehouse

Dokumen ini mendefinisikan struktur tabel, kolom, tipe data, kunci (*Primary Key / Foreign Key*), *grain*, dan batasan bisnis (*constraints*) di seluruh 5 schema pada database **`dw_project`** (PostgreSQL 18).

---

## 1. Schema `raw` (4 Tabel Staging Mentah)

Seluruh kolom sumber bertipe `TEXT` untuk menjamin ekstraksi tanpa kehilangan baris sebelum proses validasi.

### 1.1 `raw.stg_sales_raw` (99.457 baris)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `raw_sales_id` | `BIGSERIAL` | `PRIMARY KEY` | Surrogate ID baris staging. |
| `invoice_no` | `TEXT` | Nullable | Nomor faktur transaksi dari `sales_data.xlsx`. |
| `customer_id` | `TEXT` | Nullable | ID pelanggan pembayar faktur. |
| `category` | `TEXT` | Nullable | Nama kategori produk mentah. |
| `quantity` | `TEXT` | Nullable | Jumlah unit produk dibeli (teks). |
| `invoice_date` | `TEXT` | Nullable | Hasil rename kolom Excel `"invoice date"` (format tanggal campuran). |
| `price` | `TEXT` | Nullable | Total nilai penjualan baris transaksi (bukan harga satuan). |
| `shopping_mall` | `TEXT` | Nullable | Nama mal asal sebelum diseragamkan ke `Golden Bay Galleria`. |
| `_source_file` | `TEXT` | `NOT NULL` | Path relatif berkas sumber (`data/raw/internal/sales_data.xlsx`). |
| `_loaded_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Waktu ekstraksi ke staging. |

### 1.2 `raw.stg_customer_raw` (99.457 baris)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `raw_customer_id` | `BIGSERIAL` | `PRIMARY KEY` | Surrogate ID baris staging. |
| `customer_id` | `TEXT` | Nullable | ID pelanggan dari `customer_data.xlsx`. |
| `gender` | `TEXT` | Nullable | Jenis kelamin pelanggan (`Female` / `Male`). |
| `age` | `TEXT` | Nullable | Usia pelanggan (`119` baris bernilai `NULL`). |
| `payment_method` | `TEXT` | Nullable | Metode pembayaran (`Cash`, `Credit Card`, `Debit Card`). |
| `_source_file` | `TEXT` | `NOT NULL` | Path berkas sumber (`data/raw/internal/customer_data.xlsx`). |
| `_loaded_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Waktu ekstraksi ke staging. |

### 1.3 `raw.stg_ads_raw` (10.000 baris — **SINTETIS / SIMULASI**)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `raw_ads_id` | `BIGSERIAL` | `PRIMARY KEY` | Surrogate ID baris staging. |
| `user_id` | `TEXT` | Nullable | ID pengguna iklan digital (`user_id != customer_id`). |
| `age`, `gender` | `TEXT` | Nullable | Usia (`18–80`) dan gender (`Female`, `Male`). |
| `ad_views_per_day` | `TEXT` | Nullable | Tayangan iklan harian per pengguna (`0–20`). |
| `ad_clicks_per_day` | `TEXT` | Nullable | Klik iklan harian per pengguna (`0–5`). |
| `purchase_conversion_rate` | `TEXT` | Nullable | Rasio konversi pembelian simulasi (`0–100`, non-aditif). |
| `income_level`, `product_category_preference`, `preferred_payment_method`, `monthly_spend`, `average_order_value`, `weekend_shopper`, `last_purchase_date` | `TEXT` | Nullable | Kolom pendukung CSV yang tetap diarsipkan di `raw`, namun tidak dibawa ke `dw` (`last_purchase_date` 2025–2027 bukan tanggal aktivitas iklan). |
| `_source_file`, `_loaded_at` | `TEXT`, `TIMESTAMPTZ` | `NOT NULL` | Metadata audit ekstraksi (`data/raw/external/ecommerce_digital_ads_clean.csv`). |

### 1.4 `raw.stg_public_holidays` (51 baris untuk 2021–2023)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `raw_holiday_id` | `BIGSERIAL` | `PRIMARY KEY` | Surrogate ID baris staging. |
| `date`, `local_name`, `holiday_name`, `country_code`, `fixed`, `is_global`, `counties`, `launch_year`, `types` | `TEXT` | Nullable | Atribut JSON dari **Nager.Date Public Holiday API v3** (`/api/v3/PublicHolidays/{year}/US`) atau cache JSON fallback. |
| `raw_payload` | `TEXT` | Nullable | Objek JSON mentah lengkap per entri hari libur. |
| `_source_file`, `_loaded_at` | `TEXT`, `TIMESTAMPTZ` | `NOT NULL` | Sumber (`nager_api_v3` atau path cache fallback) & waktu muat. |

---

## 2. Schema `clean` & `audit` (Data Tervalidasi, Karantina, & Log ETL)

- **`clean.clean_sales` (99.457 baris):** Hasil join 1:1 tervalidasi antara penjualan dan pelanggan. Kunci utama `invoice_no VARCHAR(30) PK`, `customer_id VARCHAR(30) UNIQUE`, `invoice_date DATE`, `category_name VARCHAR(50)`, `quantity SMALLINT (>0)`, `sales_amount NUMERIC(12,2) (= price)`, `unit_price NUMERIC(12,2) (= price / quantity)`, `gender`, `age` (nullable), `age_group`, `payment_method_name`, `shopping_mall` (`'Golden Bay Galleria'`), `holiday_name`, `holiday_status`, `day_category`, `_cleaned_at`.
- **`clean.clean_ads` (10.000 baris):** Hasil validasi dan pengayaan data iklan. Kunci utama `user_id INT PK`, `age SMALLINT`, `age_group VARCHAR(20)`, `gender VARCHAR(20)`, `ad_views_per_day SMALLINT (0..20)`, `ad_clicks_per_day SMALLINT (0..5)`, `purchase_conversion_rate NUMERIC(6,2) (0..100)`, `view_band`, `click_band`, `quality_flag VARCHAR(100)`, `_cleaned_at`.
- **`clean.clean_holidays` (39 baris relevan AS Nasional & `US-CA`):** `holiday_id SERIAL PK`, `holiday_date DATE`, `holiday_name VARCHAR(150)`, `local_name`, `holiday_status` (`National Holiday` / `California Holiday` / `Observance`), `is_global BOOLEAN`, `counties`, `types`, `UNIQUE (holiday_date, holiday_name)`.
- **`clean.rejected_records` (0 baris pada dataset awal bersih):** `rejected_id BIGSERIAL PK`, `run_id VARCHAR(64)`, `source_table VARCHAR(64)`, `record_identifier VARCHAR(100)`, `rule_code VARCHAR(20)`, `rejection_reason TEXT`, `raw_record JSONB`, `rejected_at TIMESTAMPTZ`.
- **`audit.etl_run_log`:** `log_id BIGSERIAL PK`, `run_id VARCHAR(64)`, `dag_id VARCHAR(100)`, `task_name VARCHAR(100)`, `started_at TIMESTAMPTZ`, `finished_at TIMESTAMPTZ`, `status VARCHAR(20)` (`RUNNING`, `SUCCESS`, `FAILED`), `rows_read INT`, `rows_loaded INT`, `rows_rejected INT`, `error_message TEXT`.

---

## 3. Schema `dw` — 6 Tabel Dimensi

### 3.1 `dw.dim_date` (797 baris: `2021-01-01` s.d. `2023-03-08`)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `date_key` | `INT` | `PRIMARY KEY` | Kunci tanggal berformat `YYYYMMDD` (mis. `20210101`). |
| `full_date` | `DATE` | `NOT NULL UNIQUE` | Tanggal kalender ISO. |
| `year` | `SMALLINT` | `NOT NULL` | Tahun (`2021`, `2022`, `2023`). |
| `quarter` | `SMALLINT` | `CHECK (1..4)` | Kuartal kalender (`1..4`). |
| `month`, `month_name` | `SMALLINT`, `VARCHAR(15)` | `NOT NULL` | Nomor bulan (`1..12`) dan nama bulan Inggris. |
| `day`, `day_of_week`, `day_name` | `SMALLINT`, `SMALLINT`, `VARCHAR(15)` | `NOT NULL` | Hari dalam bulan (`1..31`), hari ISO (`1=Monday..7=Sunday`), nama hari. |
| `is_weekend` | `BOOLEAN` | `NOT NULL` | `TRUE` jika Sabtu/Minggu (`day_of_week IN (6,7)`). |
| `holiday_name` | `VARCHAR(150)` | Nullable | Nama hari libur AS/California (digabung `"; "` jika >1 di tanggal sama); `holiday_status` berada di `dim_day_type` (tidak diduplikasi). |

### 3.2 `dw.dim_demography` — *Conformed Dimension* (16 baris)
| Kolom | Tipe | Constraint | Keterangan |
| --- | --- | --- | --- |
| `demography_key` | `SERIAL` | `PRIMARY KEY` | Surrogate key segmen demografi. |
| `gender` | `VARCHAR(20)` | `CHECK IN ('Female','Male')` | Jenis kelamin terverifikasi di kedua dataset. |
| `age_group` | `VARCHAR(20)` | `NOT NULL` | `18-24`, `25-34`, `35-44`, `45-54`, `55-64`, `65-69`, `70+`, `Unknown`. (`UNIQUE (gender, age_group)`). |
| `coverage_scope` | `VARCHAR(20)` | `NOT NULL` | `Sales and Ads` (12 baris), `Sales only` (2 baris `Unknown`), `Ads only` (2 baris `70+`). |

### 3.3 `dw.dim_product_category` (8 baris)
- `product_category_key SERIAL PK`, `category_name VARCHAR(50) UNIQUE`, `reference_unit_price NUMERIC(12,2) (>0)`.
- Nilai: `Clothing` (`300.08`), `Cosmetics` (`40.66`), `Food & Beverage` (`5.23`), `Toys` (`35.84`), `Shoes` (`600.17`), `Souvenir` (`11.73`), `Technology` (`1050.00`), `Books` (`15.15`).

### 3.4 `dw.dim_payment_method` (3 baris)
- `payment_method_key SERIAL PK`, `payment_method_name VARCHAR(30) UNIQUE` (`Cash`, `Credit Card`, `Debit Card`).

### 3.5 `dw.dim_day_type` — *Junk Dimension* (10 baris)
- `day_type_key SERIAL PK`, `holiday_status VARCHAR(30)` (`National Holiday`, `California Holiday`, `Observance`, `Non-Holiday`, `Unknown`), `day_category VARCHAR(15)` (`Weekday`, `Weekend`), `UNIQUE (holiday_status, day_category)`.

### 3.6 `dw.dim_engagement_level` — *Band Dimension* (12 baris)
- `engagement_level_key SERIAL PK`, `view_band VARCHAR(15)` (`0-5`, `6-10`, `11-15`, `16-20`), `click_band VARCHAR(15)` (`0-1`, `2-3`, `4-5`), `level_label VARCHAR(50)`, `UNIQUE (view_band, click_band)`.

---

## 4. Schema `dw` — 3 Tabel Fakta

### 4.1 `dw.fact_sales`
- **Grain:** 1 baris per faktur transaksi penjualan (= 1 pelanggan = 1 kategori produk; **99.457 baris**).
- **Kolom:**
  - `sales_key BIGSERIAL PK`
  - `date_key INT FK -> dw.dim_date(date_key)` *(indexed)*
  - `demography_key INT FK -> dw.dim_demography(demography_key)` *(indexed)*
  - `product_category_key INT FK -> dw.dim_product_category(product_category_key)` *(indexed)*
  - `payment_method_key INT FK -> dw.dim_payment_method(payment_method_key)` *(indexed)*
  - `day_type_key INT FK -> dw.dim_day_type(day_type_key)` *(indexed)*
  - `invoice_no VARCHAR(30) NOT NULL UNIQUE` (*degenerate dimension*)
  - `customer_id VARCHAR(30) NOT NULL UNIQUE` (*audit trail*)
  - `quantity SMALLINT NOT NULL CHECK (quantity > 0)`
  - `sales_amount NUMERIC(12,2) NOT NULL CHECK (sales_amount > 0)` *(total `68.551.365,91`; `sales_amount = price`)*
  - `unit_price NUMERIC(12,2) NOT NULL CHECK (unit_price > 0)` *(`price / quantity`)*

### 4.2 `dw.fact_daily_sales`
- **Grain:** 1 baris per tanggal kalender per kategori produk, **dense / zero-filled** (**6.376 baris** = `797` hari × `8` kategori, termasuk `5` baris bernilai `0`).
- **Kolom:**
  - `daily_sales_key BIGSERIAL PK`
  - `date_key INT FK -> dw.dim_date(date_key)` *(indexed)*
  - `product_category_key INT FK -> dw.dim_product_category(product_category_key)` *(indexed)*
  - `day_type_key INT FK -> dw.dim_day_type(day_type_key)` *(indexed)*
  - `total_invoices INT NOT NULL DEFAULT 0 (>=0)` *(`SUM = 99.457`)*
  - `total_quantity INT NOT NULL DEFAULT 0 (>=0)` *(`SUM = 298.712`)*
  - `total_sales_amount NUMERIC(14,2) NOT NULL DEFAULT 0.00 (>=0)` *(`SUM = 68.551.365,91`)*
  - `UNIQUE (date_key, product_category_key)`

### 4.3 `dw.fact_marketing_engagement`
- **Grain:** 1 baris per pengguna iklan digital sintetis tanpa dimensi tanggal (**10.000 baris**).
- **Kolom:**
  - `engagement_key BIGSERIAL PK`
  - `demography_key INT FK -> dw.dim_demography(demography_key)` *(indexed)*
  - `engagement_level_key INT FK -> dw.dim_engagement_level(engagement_level_key)` *(indexed)*
  - `user_id INT NOT NULL UNIQUE` (*audit trail*, `user_id != customer_id`)
  - `ad_views_per_day SMALLINT NOT NULL CHECK (0..20)`
  - `ad_clicks_per_day SMALLINT NOT NULL CHECK (0..5)`
  - `purchase_conversion_rate NUMERIC(6,2) NOT NULL CHECK (0..100)` (**ukuran non-aditif**, hanya boleh dirata-rata)
  - `quality_flag VARCHAR(100) NOT NULL DEFAULT 'VALID'` *(indexed; 4 label saling eksklusif: `VALID` [7.157], `CONVERSION_WITHOUT_CLICKS` [1.638], `CLICKS_GT_VIEWS` [807], `ZERO_VIEWS_WITH_CLICKS` [398])*

---

## 5. Schema `mart` — 4 SQL Views Analitis (Akses `role_bi_viewer`)

Seluruh view didefinisikan dengan `WITH (security_invoker = false)` dan dimiliki oleh `role_dba`:
1. **`mart.v_sales_performance` (99.457 baris, 30 kolom):** Menggabungkan `dw.fact_sales` dengan `dim_date`, `dim_demography`, `dim_product_category`, `dim_payment_method`, dan `dim_day_type` + konstanta lokasi adaptasi `'Golden Bay Galleria'`. Melayani `app.py` dan `pages/1_Sales_Performance.py`.
2. **`mart.v_holiday_sales` (6.376 baris, 21 kolom):** Menggabungkan `dw.fact_daily_sales` (*zero-filled*) dengan `dim_date`, `dim_day_type`, dan `dim_product_category` untuk perbandingan rata-rata omzet & faktur per hari kalender di `pages/2_Holiday_Sales.py`.
3. **`mart.v_cross_channel_segment` (16 baris, 21 kolom):** Mengagregasi `dw.fact_sales` pada CTE `sales_agg` dan `dw.fact_marketing_engagement` pada CTE `ads_agg` secara terpisah per `demography_key`, lalu menggabungkannya ke `dw.dim_demography` (menyediakan metrik keseluruhan `10.000` user maupun metrik bersih `valid_*` `7.157` user). Melayani `pages/3_Cross_Channel_Segment.py`.
4. **`mart.v_marketing_engagement_summary` (294 baris agregat, 16 kolom):** Mengagregasi `dw.fact_marketing_engagement` dengan `dim_demography` dan `dim_engagement_level` per `quality_flag` (tanpa join ke penjualan) untuk melayani matriks 12 pita engagement dan profil 4 `quality_flag` pada `pages/3_Cross_Channel_Segment.py`.
