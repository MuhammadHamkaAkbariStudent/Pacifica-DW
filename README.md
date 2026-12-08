# Pacifica Retail Data Warehouse (`pacifica-dw`)

Implementasi end-to-end **Data Warehouse (Kimball Galaxy Schema pada PostgreSQL 18)**, pipeline **ETL Python 25 aturan**, orkestrasi **Apache Airflow 2.10 (`LocalExecutor`)**, kontrol akses **RBAC 4 role (*Least Privilege*)**, prosedur **Backup/Restore terverifikasi**, instrumen evaluasi **System Usability Scale (SUS)**, dan dashboard interaktif **Streamlit + Plotly** untuk studi kasus **Pacifica Retail, Inc.** (lokasi tunggal adaptasi: **Golden Bay Galleria**, California, AS).

---

## Transparansi & Label Data

> **Peringatan Data Sintetis & Adaptasi:**
> - **Data Iklan Digital (`data/raw/external/ecommerce_digital_ads_clean.csv` — `10.000` baris):** Bersifat **SINTETIS / SIMULASI** dan **tidak** memiliki ID pelanggan bersama dengan transaksi penjualan (`customer_id != user_id`). Seluruh analisis lintas kanal dilakukan melalui *Conformed Dimension* `DIM_DEMOGRAPHY` pada tingkat agregat segmen dan bersifat **asosiasi**, bukan hubungan sebab-akibat/atribusi. Baris beranomali (`2.843` baris) **tidak dibuang**, melainkan ditandai pada `quality_flag`.
> - **Data Penjualan & Pelanggan (`data/raw/internal/*.xlsx` — `99.457` faktur):** Diadaptasi dari dataset publik Kaggle dengan penyeragaman 10 mal ke lokasi tunggal fiktif **Golden Bay Galleria** (California, AS) dalam mata uang USD (simulasi). Konversi IDR pada dashboard hanya dilakukan di lapisan antarmuka (UI).
> - **Kalender Hari Libur (`2021–2023`):** Diambil dari **Nager.Date Public Holiday API v3** (difilter untuk hari libur nasional AS & negara bagian California `US-CA`), dilengkapi mekanisme *offline fallback* otomatis ke cache `data/raw/external/holidays_us_2021_2023.json`.

---

## Ringkasan Arsitektur & Hasil Rekonsiliasi Terverifikasi

- **Database:** PostgreSQL 18 (`dw_project`) dengan 5 schema (`raw`, `clean`, `dw`, `mart`, `audit`).
- **Model Dimensional (`schema dw`):**
  - **3 Tabel Fakta:**
    - `dw.fact_sales` — **99.457** faktur; `SUM(sales_amount)` = **`$68,551,365.91`** (`sales_amount = price`, selisih `0.00`).
    - `dw.fact_daily_sales` — **6.376** baris (*dense / zero-filled*: `797` hari × `8` kategori, `5` baris bernilai `0`); `SUM(total_invoices)` = **99.457**; `SUM(total_sales_amount)` = **`$68,551,365.91`**.
    - `dw.fact_marketing_engagement` — **10.000** pengguna iklan (`7.157 VALID`, `1.638 CONVERSION_WITHOUT_CLICKS`, `807 CLICKS_GT_VIEWS`, `398 ZERO_VIEWS_WITH_CLICKS`).
  - **6 Tabel Dimensi:** `dim_date` (**797** hari kontinu `2021-01-01`..`2023-03-08`), `dim_demography` (**16** segmen), `dim_product_category` (**8** kategori), `dim_payment_method` (**3** metode), `dim_engagement_level` (**12** pita), `dim_day_type` (**10** kombinasi).
- **Data Mart (`schema mart`):** 4 SQL Views (`v_sales_performance`, `v_holiday_sales`, `v_cross_channel_segment`, `v_marketing_engagement_summary`) dimiliki oleh `role_dba` (`security_invoker = false`).
- **4 Role Teknis RBAC:**
  - `role_dba` — Administrasi penuh database & pemilik objek/view.
  - `role_etl_pipeline` — Baca/tulis + `TRUNCATE` + sequence pada `raw`, `clean`, `dw`, `audit` (tanpa hak DDL/`DROP`).
  - `role_data_analyst` — Hanya `SELECT` pada `dw` dan `mart`.
  - `role_bi_viewer` — Hanya `SELECT` pada `mart` (digunakan secara eksklusif oleh dashboard Streamlit).

---

## Quickstart (Cara Menjalankan Ulang)

1. **Siapkan `.env` lokal** dari `.env.example` dan isi password lokal:
   ```powershell
   Copy-Item .env.example .env
   ```
2. **Siapkan Virtualenv Python 3.12 & Inisialisasi Database + RBAC:**
   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   docker compose up -d postgres
   .\.venv\Scripts\python.exe scripts\setup_db.py
   ```
3. **Jalankan Pipeline ETL (Standalone atau via Apache Airflow):**
   ```powershell
   # Opsi 1: Standalone Python
   .\.venv\Scripts\python.exe etl\run_pipeline.py

   # Opsi 2: Stack penuh Docker Compose (Airflow UI di :8080 & Dashboard di :8501)
   docker compose up -d --build
   docker exec pacifica_airflow_scheduler airflow dags trigger dw_initial_load
   ```
4. **Jalankan Dashboard secara Lokal (opsional jika tidak via container `dashboard`):**
   ```powershell
   Set-Location dashboard
   ..\.venv\Scripts\streamlit.exe run app.py
   ```
5. **Jalankan Backup / Restore & Seluruh Pengujian Otomatis (`pytest`):**
   ```powershell
   & "C:\Program Files\Git\bin\bash.exe" scripts/backup_pg.sh
   & "C:\Program Files\Git\bin\bash.exe" scripts/restore_pg.sh
   .\.venv\Scripts\pytest.exe -v
   ```

---

## Dokumentasi Lengkap

- [data/README.md](data/README.md) — Rincian sumber data, adaptasi lokasi, sifat data sintetis, dan lisensi.
- [docs/architecture.md](docs/architecture.md) — Diagram arsitektur berlapis, Kimball Galaxy Schema, topologi Docker, dan matriks RBAC.
- [docs/data-dictionary.md](docs/data-dictionary.md) — Kamus data seluruh tabel & view pada 5 schema PostgreSQL 18.
- [docs/lineage.md](docs/lineage.md) — Data lineage end-to-end dan pemetaan ke-25 aturan transformasi (`CL`, `VL`, `EN`, `FM`).
- [docs/runbook.md](docs/runbook.md) — Panduan operasional, Airflow, backup/restore, pengujian, dan troubleshooting.
- [docs/backup_restore_test.md](docs/backup_restore_test.md) — Strategi *Disaster Recovery* (RPO/RTO) dan catatan bukti uji *backup* & *restore*.
- [evaluation/sus_instrument.md](evaluation/sus_instrument.md) — Protokol uji ketergunaan, 10 butir kuesioner SUS, dan panduan penggunaan `evaluation/compute_sus.py`.
- [evaluation/sus_report.md](evaluation/sus_report.md) — Hasil akhir evaluasi **System Usability Scale (SUS)** (`n = 20` responden, rata-rata **`80,75 / 100`**, *Acceptable* — *Grade A*).

---

## Status Tahapan Proyek
- [x] **Tahap 1:** Fondasi repositori (Git, `.gitignore`, `.gitattributes`, `.env.example`, dan kerangka direktori).
- [x] **Tahap 2:** Docker PostgreSQL 18, DDL schema/tabel/view, seed dimensi, dan inisialisasi RBAC (4 role).
- [x] **Tahap 3:** Pipeline ETL Python 25 aturan, integrasi Nager.Date Holiday API v3 + fallback cache, validasi, dan uji rekonsiliasi.
- [x] **Tahap 4:** Dashboard interaktif 4 halaman Streamlit + Plotly di atas `schema mart` (`role_bi_viewer`) + pengujian `AppTest`.
- [x] **Tahap 5:** Orkestrasi Apache Airflow (`dw_initial_load`), skrip backup/restore terverifikasi, evaluasi SUS (`n = 20`, skor `80,75/100`), dokumentasi lengkap, dan dukungan deployment Streamlit Community Cloud + Supabase (`scripts/migrate_to_supabase.py`).
