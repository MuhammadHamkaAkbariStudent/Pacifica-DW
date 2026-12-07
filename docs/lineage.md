# Penelusuran Alur Data (*Data Lineage*) & 25 Aturan Transformasi

Dokumen ini memetakan perjalanan setiap elemen data dari sumber mentah (`data/raw/` & REST API) melewati **25 aturan transformasi** hingga menjadi tabel Data Warehouse (`schema dw`), view Data Mart (`schema mart`), dan komponen visualisasi Streamlit (`dashboard/`).

---

## 1. Pemetaan End-to-End Sumber → DW → Data Mart → Dashboard

| Sumber Mentah | Tabel `schema raw` | Tabel `schema clean` | Tabel `schema dw` | View `schema mart` | Halaman Dashboard |
| --- | --- | --- | --- | --- | --- |
| `data/raw/internal/sales_data.xlsx` (sheet `sales_data`) | `raw.stg_sales_raw` | `clean.clean_sales` *(join 1:1 dengan customer)* | `dw.dim_date`, `dw.dim_product_category`, `dw.fact_sales`, `dw.fact_daily_sales` | `mart.v_sales_performance`, `mart.v_holiday_sales`, `mart.v_cross_channel_segment` | `app.py`, `1_Sales_Performance.py`, `2_Holiday_Sales.py`, `3_Cross_Channel_Segment.py` |
| `data/raw/internal/customer_data.xlsx` (sheet `customer_data`) | `raw.stg_customer_raw` | `clean.clean_sales` | `dw.dim_demography`, `dw.dim_payment_method`, `dw.fact_sales` | `mart.v_sales_performance`, `mart.v_cross_channel_segment` | `app.py`, `1_Sales_Performance.py`, `3_Cross_Channel_Segment.py` |
| `data/raw/external/ecommerce_digital_ads_clean.csv` *(SINTETIS)* | `raw.stg_ads_raw` *(13 kolom disimpan; 7 kolom luar cakupan berhenti di `raw`)* | `clean.clean_ads` | `dw.dim_demography`, `dw.dim_engagement_level`, `dw.fact_marketing_engagement` | `mart.v_cross_channel_segment`, `mart.v_marketing_engagement_summary` | `app.py` (KPI ringkas), `3_Cross_Channel_Segment.py` |
| Nager.Date API v3 (`/api/v3/PublicHolidays/{2021..2023}/US`) + Cache JSON | `raw.stg_public_holidays` | `clean.clean_holidays` *(filter US & `US-CA`)* | `dw.dim_date` (`holiday_name`), `dw.dim_day_type` (`holiday_status`) | `mart.v_sales_performance`, `mart.v_holiday_sales` | `2_Holiday_Sales.py` |

> **Kolom CSV Iklan yang Sengaja Dihentikan di `schema raw`:**
> `income_level`, `product_category_preference`, `preferred_payment_method`, `monthly_spend`, `average_order_value`, `weekend_shopper`, dan `last_purchase_date` (`2025–2027`, bukan tanggal aktivitas iklan) tetap diarsipkan pada `raw.stg_ads_raw` untuk audit trail, namun **tidak** dimuat ke `clean`/`dw` agar tidak menimbulkan korelasi semu dengan transaksi ritel `2021–2023`.

---

## 2. Katalog Lengkap 25 Aturan Transformasi & Lokasi Implementasi

### A. Cleaning (`CL-01` s.d. `CL-06`) — `etl/transform/cleaner.py` & `validator.py`
| Kode | Aturan Transformasi | Implementasi & Hasil Terverifikasi |
| --- | --- | --- |
| `CL-01` | Penanganan nilai kosong (`NULL`): `age` kosong pada pelanggan dipertahankan untuk dipetakan ke `'Unknown'`; kolom wajib kosong lainnya ditolak ke `clean.rejected_records`. | `parse_optional_age()` menangani `119` baris `age IS NULL` tanpa membuang transaksi. |
| `CL-02` | Pemeriksaan & penanganan duplikat pada `invoice_no`, `customer_id`, `user_id`, dan `(holiday_date, holiday_name)`. | Deduplikasi berprioritas pada hari libur; duplikat key transaksi/iklan dikarantina ke `rejected_records`. |
| `CL-03` | Normalisasi tanggal campuran `"invoice date"`: jika bagian kedua `> 12` baca `MM/DD/YYYY`; sisanya (`<= 12`) baca `DD/MM/YYYY`. | `parse_mixed_invoice_date()` menghasilkan tepat **797 tanggal unik kontinu** (`2021-01-01` s.d. `2023-03-08`). |
| `CL-04` | Trim spasi berlebih, kapitalisasi baku domain teks, dan rename kolom `"invoice date"` → `invoice_date`. | `clean_text()`, `normalize_category()`, `normalize_gender()`, `normalize_payment_method()`, dan `excel_extractor.py`. |
| `CL-05` | Penyeragaman 10 nama mal asal menjadi lokasi adaptasi tunggal `'Golden Bay Galleria'`. | `standardize_shopping_mall()` menyeragamkan seluruh `99.457` baris penjualan. |
| `CL-06` | Konversi ketat tipe numerik (`Decimal` presisi untuk uang/rasio, `int`/`SMALLINT` untuk kuantitas & metrik bulat). | `parse_strict_decimal()` & `parse_strict_int()` bebas galat *floating-point*. |

### B. Validation (`VL-01` s.d. `VL-09`) — `etl/transform/validator.py` & `etl/run_pipeline.py`
| Kode | Aturan Validasi | Implementasi & Hasil Terverifikasi |
| --- | --- | --- |
| `VL-01` | Validasi korespondensi 1:1 antara `stg_sales_raw.customer_id` dan `stg_customer_raw.customer_id`. | `transform_sales_and_customers()` memeriksa kecocokan dua arah (`99.457` pasangan 1:1). |
| `VL-02` | Validasi `quantity > 0` pada seluruh faktur penjualan. | Cek eksplisit di Python + `CHECK (quantity > 0)` di DDL PostgreSQL. |
| `VL-03` | Validasi `price > 0` dan konsistensi `unit_price = price / quantity` terhadap harga referensi masing-masing kategori produk. | Diverifikasi cocok 100% terhadap `REFERENCE_CATEGORY_PRICES` di ke-8 kategori. |
| `VL-04` | Validasi keunikan primary/natural keys sebelum pemuatan ke `clean` dan `dw`. | Dicatat melalui himpunan pelacak + constraint `PRIMARY KEY` & `UNIQUE` di PostgreSQL. |
| `VL-05` | Validasi rentang tanggal transaksi wajib berada di `2021-01-01` s.d. `2023-03-08`. | Baris di luar rentang otomatis masuk ke `clean.rejected_records` dengan kode `VL-05`. |
| `VL-06` | Validasi nilai domain: 8 kategori produk, 2 gender (`Female`, `Male`), 3 metode pembayaran, dan rentang usia wajar (`18–120`). | Diuji unit pada `tests/test_date_rules.py` (data invalid masuk `clean.rejected_records`). |
| `VL-07` | Validasi batas metrik iklan (`ad_views_per_day` `0–20`, `ad_clicks_per_day` `0–5`, `purchase_conversion_rate` `0–100`). | Baris di luar batas ditolak (`VL-07`), sedangkan anomali logika ditandai di `EN-05`. |
| `VL-08` | Validasi respons Nager.Date API: HTTP 200, struktur JSON valid, dan kelengkapan 3 tahun (`2021`, `2022`, `2023`) + fallback cache JSON. | `validate_holiday_payload()` di `etl/extract/holiday_api_extractor.py`. |
| `VL-09` | Rekonsiliasi kuantitatif jumlah baris & `SUM(sales_amount)` lintas `raw → clean → dw → mart` (selisih wajib `0.00`; gagal = pipeline `FAILED`). | `reconcile_dw()` & `verify_marts()` di `etl/run_pipeline.py` serta `sql/validation/reconciliation.sql`. |

### C. Enrichment (`EN-01` s.d. `EN-05`) — `etl/transform/enricher.py`
| Kode | Aturan Pengayaan | Implementasi & Hasil Terverifikasi |
| --- | --- | --- |
| `EN-01` | Pembentukan `age_group` (`18-24`, `25-34`, `35-44`, `45-54`, `55-64`, `65-69`, `70+`, `Unknown`). | `derive_age_group()`. |
| `EN-02` | Pemetaan ke `DIM_DEMOGRAPHY` (16 segmen) beserta atribut `coverage_scope` (`Sales and Ads`, `Sales only`, `Ads only`). | `sql/35_seed_dimensions.sql` & lookup FK saat load fakta. |
| `EN-03` | Pencocokan tanggal penjualan & kalender `DIM_DATE` ke daftar hari libur AS/California (`US-CA`), menggabungkan hari libur ganda dengan `"; "`. | `build_holiday_lookup()` (mis. `"Columbus Day; Indigenous Peoples' Day"`). |
| `EN-04` | Klasifikasi `holiday_status` (prioritas `National Holiday > California Holiday > Observance > Non-Holiday`) dan `day_category` (`Weekday`/`Weekend`) ke `DIM_DAY_TYPE`. | `classify_holiday_status()` & `derive_day_category()`. |
| `EN-05` | Penandaan 4 label `quality_flag` saling eksklusif pada iklan (`VALID`, `ZERO_VIEWS_WITH_CLICKS`, `CLICKS_GT_VIEWS`, `CONVERSION_WITHOUT_CLICKS`) tanpa membuang baris, serta pemetaan 12 pita `DIM_ENGAGEMENT_LEVEL`. | `derive_ads_quality_flag()` & `derive_engagement_bands()` (`2.843` anomali ditandai, `0` dibuang). |

### D. Formatting (`FM-01` s.d. `FM-05`) — `etl/transform/formatter.py` & `etl/load/`
| Kode | Aturan Pemformatan | Implementasi & Hasil Terverifikasi |
| --- | --- | --- |
| `FM-01` | Standarisasi penamaan kolom `snake_case` dan tipe data target PostgreSQL 18. | Seluruh DDL `sql/10_raw.sql` s.d. `sql/40_mart.sql`. |
| `FM-02` | Perhitungan nilai penjualan: **`sales_amount = price`** (**DILARANG** dikali `quantity`) dan `unit_price = price / quantity`. | `compute_sales_amounts()` → total eksak `68.551.365,91`. |
| `FM-03` | Pembentukan `date_key` integer `YYYYMMDD` dan surrogate keys (`SERIAL`/`BIGSERIAL`) pada dimensi & fakta. | `format_date_key()` & lookup join di `etl/load/load_facts.py`. |
| `FM-04` | Pembentukan atribut kalender lengkap `DIM_DATE` (`year`, `quarter`, `month`, `month_name`, `day`, `day_of_week`, `day_name`, `is_weekend`, `holiday_name`). | `build_dim_date_row()` & `load_dim_date()`. |
| `FM-05` | Penyimpanan `purchase_conversion_rate` sebagai `NUMERIC(6,2)` non-aditif serta materialisasi `FACT_DAILY_SALES` secara *dense / zero-filled* (`6.376` baris). | `format_conversion_rate()` & `load_fact_daily_sales()`. |
