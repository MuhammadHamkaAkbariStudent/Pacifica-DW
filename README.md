# Pacifica Retail Data Warehouse (`pacifica-dw`)

Data Warehouse, pipeline ETL, orkestrasi Apache Airflow, dan dashboard analitik Streamlit + Plotly untuk studi kasus fiktif **Pacifica Retail, Inc.** (lokasi tunggal: **Golden Bay Galleria**, California, AS).

## Tujuan Proyek
- Membangun Data Warehouse berbasis **Kimball Galaxy Schema** di PostgreSQL 18 (`postgres:18`, 3 tabel fakta dan 6 tabel dimensi) beserta lapisan Data Mart (`schema mart`).
- Mengimplementasikan pipeline ETL Python dengan 25 aturan pembersihan, validasi, pengayaan, dan pemformatan data, dilengkapi audit log dan uji rekonsiliasi otomatis.
- Menyediakan dashboard interaktif Streamlit + Plotly dengan kontrol akses *least privilege* berbasis 4 role teknis (`role_dba`, `role_etl_pipeline`, `role_data_analyst`, `role_bi_viewer`), di mana dashboard hanya terhubung melalui `role_bi_viewer` ke `schema mart`.

## Transparansi & Label Data
> **Peringatan Data Sintetis & Adaptasi:**
> - Dataset pemasaran/iklan digital (`data/raw/external/`) bersifat **SINTETIS / SIMULASI** dan **tidak** memiliki relasi ID pelanggan langsung dengan transaksi penjualan (`customer_id != user_id`). Analisis lintas kanal hanya dilakukan pada level segmen demografi (`DIM_DEMOGRAPHY`) sebagai **asosiasi**, bukan hubungan sebab-akibat.
> - Dataset penjualan ritel (`data/raw/internal/`) diadaptasi dari dataset publik Kaggle dengan lokasi diseragamkan ke satu mal fiktif (**Golden Bay Galleria**, California, AS) dan nilai transaksi diperlakukan dalam USD (simulasi).

## Status Pengerjaan
- [x] **Tahap 1:** Fondasi repositori (Git, konfigurasi dasar, `AGENTS.md`, stub dokumentasi, dan kerangka direktori).
- [ ] **Tahap 2:** Docker PostgreSQL 18, DDL schema/tabel/view, dan inisialisasi RBAC (4 role).
- [ ] **Tahap 3:** Pipeline ETL Python, integrasi Nager.Date Holiday API, validasi, dan uji rekonsiliasi.
- [ ] **Tahap 4:** Dashboard interaktif Streamlit + Plotly.
- [ ] **Tahap 5:** Orkestrasi Airflow, skrip backup/restore, evaluasi SUS, dan dokumentasi akhir.
