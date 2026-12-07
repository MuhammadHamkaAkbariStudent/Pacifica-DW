# Runbook Operasional — Pacifica Retail Data Warehouse (`pacifica-dw`)

Panduan operasional langkah demi langkah untuk menjalankan, memantau, mencadangkan (*backup*), memulihkan (*restore*), dan memverifikasi **Pacifica Retail Data Warehouse**, orkestrasi **Apache Airflow**, serta dashboard **Streamlit + Plotly**.

---

## 1. Prasyarat Lingkungan

- **Docker Desktop** (aktif dengan Docker Compose v2).
- **Python 3.12** (disarankan untuk pengembangan/pengujian lokal di `.venv/`).
- **Git** & **Git Bash** (di Windows tersedia di `C:\Program Files\Git\bin\bash.exe` untuk menjalankan skrip `scripts/*.sh`).

---

## 2. Konfigurasi Kredensial (`.env`)

1. Salin template `.env.example` menjadi `.env` (berkas `.env` diabaikan oleh Git):
   ```powershell
   Copy-Item .env.example .env
   ```
2. Isi seluruh variabel password dengan kredensial kuat lokal Anda:
   - `POSTGRES_HOST=127.0.0.1`
   - `POSTGRES_PORT=5432` *(atau `5433` di Windows apabila port `5432` masuk ke Windows excluded TCP port range)*
   - `POSTGRES_DB=dw_project`
   - `POSTGRES_USER` & `POSTGRES_PASSWORD` (superuser kontainer PostgreSQL 18)
   - `DBA_PW`, `ETL_PIPELINE_PW`, `DATA_ANALYST_PW`, `BI_VIEWER_PW` (password 4 role teknis RBAC)
   - `AIRFLOW_DB_PASSWORD`, `AIRFLOW_ADMIN_USER`, `AIRFLOW_ADMIN_PASSWORD` (metadata DB & akun UI Airflow)

---

## 3. Inisialisasi Database, DDL, & RBAC

```powershell
# 1. Buat virtualenv Python 3.12 dan pasang dependensi
py -3.12 -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 2. Nyalakan PostgreSQL 18 untuk Data Warehouse
docker compose up -d postgres

# 3. Terapkan seluruh DDL (00_schemas..40_mart) + seed dimensi + 4 role RBAC (idempotent)
.\.venv\Scripts\python.exe scripts\setup_db.py
```

---

## 4. Menjalankan Pipeline ETL & Verifikasi Rekonsiliasi

### Opsi A — Eksekusi Standalone (Python / Shell)
```powershell
# Melalui Python langsung:
.\.venv\Scripts\python.exe etl\run_pipeline.py

# Atau melalui Git Bash:
& "C:\Program Files\Git\bin\bash.exe" scripts/run_etl.sh
```

### Opsi B — Orkestrasi Penuh melalui Apache Airflow (`LocalExecutor`)
```powershell
# 1. Nyalakan seluruh layanan (postgres DW, airflow-postgres, airflow-init, webserver, scheduler, dashboard)
docker compose up -d --build

# 2. Trigger manual DAG dw_initial_load via CLI:
docker exec pacifica_airflow_scheduler airflow dags trigger dw_initial_load

# 3. Pantau status eksekusi DAG run:
docker exec pacifica_airflow_scheduler airflow dags list-runs -d dw_initial_load
```
Antarmuka web Airflow dapat diakses pada `http://localhost:8080` menggunakan `AIRFLOW_ADMIN_USER` dan `AIRFLOW_ADMIN_PASSWORD` dari `.env`.

---

## 5. Menjalankan Dashboard Analitik Streamlit + Plotly

- **Melalui Docker Compose:** Otomatis aktif di `http://localhost:8501` ketika `docker compose up -d` dijalankan.
- **Secara Lokal (untuk pengembangan cepat dengan tema `.streamlit/config.toml`):**
  ```powershell
  Set-Location dashboard
  ..\.venv\Scripts\streamlit.exe run app.py
  ```
  *(Dashboard selalu terhubung menggunakan `role_bi_viewer` dan hanya membaca `schema mart`).*

---

## 6. Prosedur Backup & Restore Database (`pg_dump` / `pg_restore`)

Seluruh berkas dump disimpan di direktori `backups/` (ter-gitignore) dalam format custom terkompresi (`-Fc`).

### Membuat Backup
```powershell
& "C:\Program Files\Git\bin\bash.exe" scripts/backup_pg.sh
```

### Memulihkan Backup (*Restore* + Sinkronisasi RBAC + Rekonsiliasi Otomatis)
```powershell
# Otomatis memilih berkas .dump terbaru di backups/ (atau berikan path spesifik sebagai argumen):
& "C:\Program Files\Git\bin\bash.exe" scripts/restore_pg.sh
```
Skrip `restore_pg.sh` menjalankan 4 langkah pengaman:
1. Memastikan ke-4 role cluster tersedia di `pg_roles`.
2. Menjalankan `pg_restore --clean --if-exists --exit-on-error`.
3. Menjalankan `scripts/init_roles.py` untuk menyinkronkan ulang ownership `role_dba` & grants *least privilege*.
4. Menjalankan `sql/validation/reconciliation.sql` dan memastikan ke-9 pemeriksaan berstatus **`PASS`**.

---

## 7. Menjalankan Suite Pengujian Otomatis (`pytest`)

```powershell
.\.venv\Scripts\pytest.exe -v
```
Mencakup pengujian:
- `tests/test_rbac.py` — Struktur DDL, kepemilikan view `role_dba`, dan isolasi hak akses ke-4 role.
- `tests/test_date_rules.py` — Aturan tanggal campuran `CL-03`, `sales_amount = price`, 4 `quality_flag` eksklusif, fallback offline API Nager.Date, dan bukti karantina `clean.rejected_records`.
- `tests/test_reconciliation.py` — Rekonsiliasi 9 pemeriksaan `reconciliation.sql`, angka eksak DW & `mart.*` via `role_bi_viewer`, serta pencatatan `audit.etl_run_log`.
- `tests/test_dashboard.py` — Audit isolasi kode statis dashboard, rekonsiliasi `dashboard/queries.py`, dan *headless UI test* (`AppTest`) pada ke-4 halaman.
- `tests/test_sus_evaluation.py` — Rumus kalkulator SUS, kebersihan template CSV, verifikasi line-ending LF pada `scripts/*.sh`, dan struktur DAG Airflow.

---

## 8. Troubleshooting Umum di Windows

1. **Error `bind: An attempt was made to access a socket in a way forbidden by its access permissions` pada port `5432`:**
   - Penyebab: Port `5432` masuk ke *Windows excluded TCP port range* (Hyper-V/WinNAT).
   - Solusi: Ubah `POSTGRES_PORT=5433` di `.env`, lalu jalankan `docker compose up -d postgres`. Layanan internal Docker (`airflow-*` dan `dashboard`) tetap otomatis terhubung ke `postgres:5432` melalui jaringan internal Docker.
2. **Error `tls: failed to verify certificate` / `schannel: SEC_E_UNTRUSTED_ROOT` saat `docker build` atau `git push`:**
   - Penyebab: Proxy kampus/kantor atau antivirus HTTPS inspection menyuntikkan Root CA lokal.
   - Solusi: Untuk Git di Windows, selaraskan backend SSL atau tambahkan CA jaringan ke trust store; untuk Docker Desktop, lakukan `docker pull` image dasar melalui Docker Daemon yang membaca Windows Certificate Store.
