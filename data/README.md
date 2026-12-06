# Dokumentasi Data (`data/`)

> **Aturan Perlindungan Aset:** Jangan mengubah atau menghapus berkas apa pun di dalam `data/raw/`.

## 1. Struktur Direktori
- `data/raw/internal/` — Data transaksi ritel dan pelanggan (sumber mentah, tidak dimodifikasi).
- `data/raw/external/` — Data iklan digital eksternal (sintetis) serta cache respons API hari libur publik (`holidays_us_2021_2023.json` dari Nager.Date Public Holiday API v3).
- `data/processed/` — Direktori cadangan untuk artefak olahan lokal bila diperlukan. Data olahan utama hasil pembersihan dan validasi disimpan terpusat di PostgreSQL pada **`schema clean`** (`dw_project`).

## 2. Daftar Sumber Data & Adaptasi

| Lokasi Berkas | Sifat Data | Ringkasan Sumber & Adaptasi |
| --- | --- | --- |
| `data/raw/internal/sales_data.xlsx` | Dataset publik Kaggle (**Diadaptasi**) | 99.457 baris transaksi ritel (`2021-01-01` s.d. `2023-03-08`). Kolom `price` merepresentasikan total nilai per baris (`sales_amount = price`). Seluruh nama mal diseragamkan ke lokasi tunggal fiktif **Golden Bay Galleria** (California, AS) pada tahap transformasi; nilai diperlakukan dalam USD (simulasi). |
| `data/raw/internal/customer_data.xlsx` | Dataset publik Kaggle (**Diadaptasi**) | 99.457 baris profil pelanggan (relasi 1:1 dengan `sales_data.xlsx`). Mengandung 119 nilai `age` kosong yang dipetakan ke `age_group = 'Unknown'` tanpa membuang transaksi. |
| `data/raw/external/ecommerce_digital_ads_clean.csv` | **SINTETIS / SIMULASI** | 10.000 baris data interaksi iklan digital (gender `Female` & `Male`). Tidak memiliki ID pelanggan bersama dengan data penjualan (`customer_id != user_id`) dan tidak terhubung ke `DIM_DATE`. Baris anomali tetap dipertahankan dengan penanda `quality_flag`. |
| `data/raw/external/holidays_us_2021_2023.json` | Data referensi publik | Cache respons REST API **Nager.Date Public Holiday API v3** (`51` entri mentah tahun 2021–2023 untuk AS; `39` entri relevan nasional AS & California `US-CA`). |

## 3. Lisensi & Ketentuan Penggunaan
- **Dataset Penjualan & Pelanggan (`data/raw/internal/`):** Berasal dari dataset publik di Kaggle; penggunaan dan distribusi ulang mengikuti ketentuan lisensi pemilik dataset asli di Kaggle.
- **Dataset Iklan Digital (`data/raw/external/ecommerce_digital_ads_clean.csv`):** Data sintetis/simulasi untuk keperluan studi kasus dan analitik pendidikan/portofolio; tidak merepresentasikan performa kampanye iklan nyata.
- **Nager.Date Public Holiday API:** Data referensi hari libur publik dari layanan Nager.Date sesuai ketentuan lisensi publik proyek tersebut.
