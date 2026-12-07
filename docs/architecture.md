# Arsitektur Sistem & Keamanan — Pacifica Retail Data Warehouse

Dokumen ini menjelaskan rancangan arsitektur berlapis (*multi-layer Data Warehouse*), pemodelan dimensional **Kimball Galaxy Schema**, mekanisme kontrol akses berbasis peran (**RBAC *Least Privilege***), serta topologi containerisasi untuk studi kasus **Pacifica Retail, Inc.** (**Golden Bay Galleria**, California, AS).

---

## 1. Diagram Arsitektur End-to-End

```mermaid
flowchart LR
    subgraph Sources["1. Sumber Data"]
        S1["sales_data.xlsx<br/>(99.457 baris · Adaptasi)"]
        S2["customer_data.xlsx<br/>(99.457 baris · 119 age NULL)"]
        S3["ecommerce_digital_ads_clean.csv<br/>(10.000 baris · SINTETIS)"]
        S4["Nager.Date Holiday API v3<br/>+ Fallback JSON Cache (2021-2023)"]
    end

    subgraph Orchestration["2. Orkestrasi & ETL"]
        AF["Apache Airflow 2.10 (LocalExecutor)<br/>DAG: dw_initial_load (schedule=None)"]
        PY["Python 3.12 ETL Pipeline<br/>25 Aturan (CL / VL / EN / FM)"]
    end

    subgraph PG["3. PostgreSQL 18 (dw_project)"]
        RAW["schema raw<br/>4 Tabel Staging (TEXT)"]
        CLEAN["schema clean<br/>clean_sales, clean_ads,<br/>clean_holidays, rejected_records"]
        DW["schema dw<br/>Kimball Galaxy Schema<br/>6 Dimensi + 3 Fakta"]
        MART["schema mart<br/>4 SQL Views Analitis<br/>(owner: role_dba)"]
        AUDIT["schema audit<br/>etl_run_log"]
    end

    subgraph BI["4. Penyajian Analitik"]
        ST["Streamlit 1.68 + Plotly 5.24<br/>4 Halaman Interaktif<br/>(koneksi: role_bi_viewer)"]
    end

    S1 & S2 & S3 & S4 --> PY
    AF -.->|"memicu & memantau"| PY
    PY -->|"Extract"| RAW
    RAW -->|"Transform & Validate"| CLEAN
    CLEAN -->|"Load (Upsert Dim / Reload Fact)"| DW
    DW -->|"security_invoker = false"| MART
    PY -->|"Mencatat status & metrik"| AUDIT
    MART -->|"SELECT only (role_bi_viewer)"| ST
```

---

## 2. Lapisan Penyimpanan PostgreSQL 18 (`dw_project`)

Database tunggal `dw_project` diorganisasikan ke dalam **5 schema** terpisah:

1. **`schema raw` (Staging Area):**
   - Menyimpan salinan mentah apa adanya dari 4 sumber data (`stg_sales_raw`, `stg_customer_raw`, `stg_ads_raw`, `stg_public_holidays`).
   - Seluruh kolom bisnis bertipe `TEXT` untuk mencegah kegagalan baca di tahap ekstraksi, dilengkapi kolom jejak audit `_source_file` dan `_loaded_at`.
2. **`schema clean` (Validated & Standardized Area):**
   - Menyimpan hasil pembersihan, validasi, pengayaan, dan pemformatan 25 aturan (`clean_sales`, `clean_ads`, `clean_holidays`).
   - Menyediakan tabel karantina `clean.rejected_records` (menyimpan payload `JSONB`, `rule_code`, dan `rejection_reason` bagi baris yang melanggar aturan kualitas data).
3. **`schema dw` (Dimensional Core — Kimball Galaxy Schema):**
   - Memuat **6 tabel dimensi** dan **3 tabel fakta** yang berbagi dimensi terkonformasi (*conformed dimensions*), khususnya `DIM_DEMOGRAPHY` (penghubung penjualan & iklan pada level agregat segmen), `DIM_DATE`, `DIM_PRODUCT_CATEGORY`, dan `DIM_DAY_TYPE`.
   - Seluruh Foreign Key pada ketiga tabel fakta dilengkapi indeks **B-Tree** untuk mempercepat agregasi analitis.
4. **`schema mart` (Semantic Consumption Layer):**
   - Berisi **4 SQL Views** (`v_sales_performance`, `v_holiday_sales`, `v_cross_channel_segment`, `v_marketing_engagement_summary`) yang dimiliki oleh `role_dba` dengan `security_invoker = false`.
   - Mengenkapsulasi aturan bisnis kritis — termasuk larangan join langsung antarbaris penjualan dan baris iklan (`v_cross_channel_segment` wajib mengagregasi kedua fakta pada CTE terpisah sebelum digabung ke `DIM_DEMOGRAPHY`).
5. **`schema audit` (Operational Observability):**
   - Memuat `audit.etl_run_log` yang mencatat waktu mulai/selesai, status (`RUNNING`, `SUCCESS`, `FAILED`), jumlah baris dibaca/dimuat/ditolak, dan pesan galat untuk setiap eksekusi standalone maupun Airflow DAG.

---

## 3. Model Dimensional Kimball Galaxy Schema

Alasan pemilihan **Galaxy Schema** (*Fact Constellation*):
- Proses bisnis **Penjualan Ritel** memiliki stempel tanggal transaksi (`2021-01-01` s.d. `2023-03-08`, grain faktur pada `FACT_SALES` dan grain harian *dense/zero-filled* pada `FACT_DAILY_SALES`).
- Proses **Interaksi Iklan Digital Sintetis** (`FACT_MARKETING_ENGAGEMENT`) ber-grain 1 baris per pengguna iklan tanpa tanggal aktivitas iklan dan tanpa ID pelanggan bersama (`customer_id != user_id`).
- Galaxy Schema memungkinkan ketiga tabel fakta hidup berdampingan secara jujur tanpa memaksakan kunci asing semu, dihubungkan secara sah melalui *Conformed Dimension* **`DIM_DEMOGRAPHY`**.

*(Lihat berkas sumber diagram ERD pada `docs/diagrams/galaxy_schema.mmd` dan rincian kolom pada `docs/data-dictionary.md`).*

---

## 4. Tata Kelola Keamanan & Matriks RBAC (*Least Privilege*)

Seluruh kredensial dikelola melalui berkas `.env` lokal (di-gitignore) dan diinisialisasi secara *idempotent* oleh `scripts/init_roles.py` + `sql/90_roles.sql`. Akses default `PUBLIC` telah dicabut dari seluruh schema.

| Role PostgreSQL | Peruntukan Pengguna / Sistem | `raw` | `clean` | `dw` | `mart` | `audit` | Hak DDL (`CREATE`/`ALTER`/`DROP`) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `role_dba` | Administrator Data Warehouse & pemilik seluruh objek/view | `ALL` (Owner) | `ALL` (Owner) | `ALL` (Owner) | `ALL` (Owner) | `ALL` (Owner) | **Ya** |
| `role_etl_pipeline` | Pipeline ETL Python & Worker Airflow | `DML` + `TRUNCATE` + `SEQ` | `DML` + `TRUNCATE` + `SEQ` | `DML` + `TRUNCATE` + `SEQ` | Tidak ada | `DML` + `TRUNCATE` + `SEQ` | **Tidak** |
| `role_data_analyst` | Analis Data Internal (eksplorasi SQL ad-hoc) | Tidak ada | Tidak ada | `SELECT` | `SELECT` | Tidak ada | **Tidak** |
| `role_bi_viewer` | **Dashboard Streamlit** & Manajer Bisnis | Tidak ada | Tidak ada | **Tidak ada** | **`SELECT` saja** | Tidak ada | **Tidak** |

**Catatan Governance Operasional:**
- *Sales Operations Staff* (*Operational Data Steward*) bekerja pada sistem sumber operasional dan tidak diberi akun akses langsung ke database PostgreSQL; pemantauan kualitas & metrik dilakukan melalui antarmuka dashboard yang berjalan di bawah `role_bi_viewer`.
- Karena keempat view pada `schema mart` dimiliki oleh `role_dba` dengan `security_invoker = false`, `role_bi_viewer` dapat mengeksekusi `SELECT` pada `mart.*` dengan aman tanpa pernah memiliki hak `USAGE` atau `SELECT` ke `dw.*`.

---

## 5. Topologi Container & Jaringan (`docker-compose.yml`)

| Layanan Container | Image / Dockerfile | Port Host (Bind Lokal) | Keterangan & Isolasi |
| --- | --- | --- | --- |
| `postgres` (`pacifica_postgres`) | `postgres:18` | `127.0.0.1:${POSTGRES_PORT:-5432}:5432` | Database utama `dw_project` (volume `pacifica_dw_pgdata` pada `/var/lib/postgresql`). |
| `airflow-postgres` (`pacifica_airflow_postgres`) | `postgres:16` | *Tidak diekspos ke host* | Database metadata `airflow_meta` terpisah sepenuhnya dari `dw_project`. |
| `airflow-init` | `docker/Dockerfile.etl` (`apache/airflow:2.10.5-python3.12`) | - | Menjalankan migrasi metadata DB Airflow & pembuatan akun admin dari `.env`. |
| `airflow-webserver` | `docker/Dockerfile.etl` | `127.0.0.1:8080:8080` | Antarmuka web Apache Airflow (`LocalExecutor`). |
| `airflow-scheduler` | `docker/Dockerfile.etl` | *Internal saja* | Penjadwal & eksekutor DAG `dw_initial_load` (override `POSTGRES_HOST=postgres`, `POSTGRES_PORT=5432`). |
| `dashboard` (`pacifica_dashboard`) | `docker/Dockerfile.dashboard` (`python:3.12-slim`) | `127.0.0.1:8501:8501` | Aplikasi Streamlit + Plotly yang hanya menerima kredensial `role_bi_viewer`. |
