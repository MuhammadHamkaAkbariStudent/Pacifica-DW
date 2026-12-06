# AGENTS.md — Aturan Keras Proyek Pacifica DW

Dokumen ini memuat aturan keras yang wajib dipatuhi oleh seluruh pengembang dan coding agent selama membangun **Pacifica Retail Data Warehouse (`pacifica-dw`)**.

## 1. Model Data (Kimball Galaxy Schema)
- **3 Tabel Fakta (`schema dw`):**
  - `FACT_SALES`
  - `FACT_DAILY_SALES`
  - `FACT_MARKETING_ENGAGEMENT`
- **6 Tabel Dimensi (`schema dw`):**
  - `DIM_DATE`
  - `DIM_DEMOGRAPHY` *(Conformed Dimension)*
  - `DIM_PRODUCT_CATEGORY`
  - `DIM_PAYMENT_METHOD`
  - `DIM_DAY_TYPE` *(Junk Dimension)*
  - `DIM_ENGAGEMENT_LEVEL` *(Band Dimension)*

## 2. Aturan Transformasi & Kualitas Data
- **Perhitungan Penjualan:** Kolom `price` pada data sumber adalah total nilai baris, bukan harga satuan. Wajib menetapkan `sales_amount = price` (**JANGAN** dikali `quantity`) dan `unit_price = price / quantity`.
- **Aturan Parsing Tanggal (`CL-03`):** Kolom `"invoice date"` bertipe string campuran. Jika bagian kedua > 12 baca sebagai `MM/DD/YYYY`; sisanya (bagian kedua ≤ 12) baca sebagai `DD/MM/YYYY`. Rentang hasil wajib **797 hari kontinu**: `2021-01-01` s.d. `2023-03-08`.
- **Larangan Join Lintas Kanal:** **DILARANG** melakukan join langsung antarbaris penjualan dan baris iklan (`customer_id != user_id`). Analisis lintas kanal hanya boleh dilakukan dengan mengagregasi masing-masing tabel fakta per segmen `DIM_DEMOGRAPHY` terlebih dahulu (bersifat asosiasi, bukan sebab-akibat).
- **Anomali Iklan:** Baris iklan dengan nilai tidak logis (mis. klik > tayangan, tayangan 0 namun klik > 0, konversi > 0 namun klik 0) **TIDAK dibuang**; wajib ditandai pada kolom `quality_flag` dan tetap dimuat ke `FACT_MARKETING_ENGAGEMENT`.
- **Desain `FACT_DAILY_SALES`:** Dimuat penuh dengan baris nol (*dense / zero-filled*) sebanyak **6.376 baris** (`797` tanggal × `8` kategori produk; kombinasi tanpa transaksi diisi `0`).

## 3. Arsitektur Dashboard & Akses Data (RBAC)
- Dashboard **Streamlit + Plotly** hanya boleh membaca **`schema mart`** melalui role PostgreSQL **`analyst_reader`**.
- Dilarang membaca `schema raw`, `schema clean`, atau berkas Excel/CSV mentah langsung dari dashboard.
- Mata uang di DW adalah USD (simulasi); konversi IDR (jika ada) hanya dilakukan di lapisan UI. Wajib menampilkan label jelas bahwa data iklan bersifat **SINTETIS / SIMULASI** dan lokasi mal (`Golden Bay Galleria`) adalah hasil **ADAPTASI**.

## 4. Target Uji Rekonsiliasi (`PASS` Wajib)
- `dw.fact_sales`: **99.457** faktur; total `sales_amount` = **68.551.365,91** (selisih `0.00`).
- `dw.fact_daily_sales`: **6.376** baris (zero-filled); `SUM(total_invoices)` = **99.457**; `SUM(total_sales_amount)` = **68.551.365,91**.
- `dw.fact_marketing_engagement`: **10.000** pengguna iklan (gender hanya `Female` & `Male` sesuai berkas CSV di `data/raw/external/ecommerce_digital_ads_clean.csv`; seluruh anomali terdeteksi di `quality_flag` tanpa dibuang).
- Dimensi:
  - `dw.dim_date`: **797** baris (`2021-01-01` s.d. `2023-03-08`)
  - `dw.dim_demography`: **16** baris (`Female`/`Male` × 8 `age_group`)
  - `dw.dim_product_category`: **8** baris
  - `dw.dim_payment_method`: **3** baris
  - `dw.dim_engagement_level`: **12** baris
  - `dw.dim_day_type`: ≤ **10** baris

## 5. Keamanan & Perlindungan Aset
- **DILARANG** menaruh password asli di berkas SQL, Python, konfigurasi, maupun Git (gunakan `.env` lokal yang di-gitignore).
- **DILARANG** menjalankan `DROP TABLE` atau `DROP SCHEMA` tanpa konfirmasi eksplisit dari pengguna.
- **DILARANG** mengubah atau menghapus berkas apa pun di dalam `data/raw/` dan `context/`.
