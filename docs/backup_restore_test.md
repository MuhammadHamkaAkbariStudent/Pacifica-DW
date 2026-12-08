# Strategi Disaster Recovery & Bukti Uji Backup/Restore

Dokumen ini merangkum strategi pencadangan (*backup*), pemulihan bencana (*disaster recovery* / RPO–RTO), serta hasil pengujian aktual pada **Pacifica Retail Data Warehouse (`dw_project`)**.

---

## 1. Matriks Strategi Backup, Retensi, & Target RPO/RTO

| Komponen | Strategi Backup | Frekuensi | Retensi | Lokasi Simpan | Target RPO / RTO |
| --- | --- | --- | --- | --- | --- |
| Database PostgreSQL 18 (`dw_project`) | `pg_dump -Fc` terkompresi ([scripts/backup_pg.sh](../scripts/backup_pg.sh)) | Setiap ETL selesai & mingguan | 30 hari | `backups/` lokal (ter-`.gitignore`) | Sejak ETL terakhir / `≤ 4 jam` |
| Berkas sumber data | Arsip lokal terkendali | Saat ada pembaruan | Selama proyek | `data/raw/` | Versi terakhir / `≤ 1 jam` |
| Kode ETL, DAG, SQL, & Dashboard | Kontrol versi Git | Setiap *commit* | Permanen | GitHub (`Pacifica-DW`) | *Commit* terakhir / `≤ 1 jam` |

---

## 2. Mekanisme Pemulihan (*Recovery Mechanism*)

Skrip [scripts/restore_pg.sh](../scripts/restore_pg.sh) menjalankan 4 tahapan otomatis:
1. Memastikan 4 role RBAC cluster tersedia di `pg_roles`.
2. Menjalankan `pg_restore --clean --if-exists --exit-on-error` dari berkas `.dump` terbaru di `backups/`.
3. Menjalankan [scripts/init_roles.py](../scripts/init_roles.py) untuk menyinkronkan ulang kepemilikan `role_dba` dan hak akses *least privilege* ([sql/90_roles.sql](../sql/90_roles.sql)).
4. Menjalankan [sql/validation/reconciliation.sql](../sql/validation/reconciliation.sql) untuk memverifikasi kesesuaian data 100%.

---

## 3. Catatan Bukti Uji Backup & Restore Aktual

- **Tanggal Uji:** 7 Desember 2026
- **Berkas Arsip Dump:** `backups/pacifica_dw_20261207T043149Z.dump`
- **Ukuran Arsip Terkompresi (`-Fc`):** `6.897.970` bytes (`6,58 MB`)
- **Waktu Pemulihan (`pg_restore` + sinkronisasi RBAC):** `< 5 detik`
- **Hasil Verifikasi Pasca-Restore (`sql/validation/reconciliation.sql`):**
  - `dw.fact_sales`: **`99.457` baris**, `SUM(sales_amount)` = **`$68,551,365.91`** (`PASS`, selisih `0` / `0.00`)
  - `dw.fact_daily_sales`: **`6.376` baris** (`5` baris nol), `SUM(total_sales_amount)` = **`$68,551,365.91`** (`PASS`)
  - `dw.fact_marketing_engagement`: **`10.000` baris** (`7.157 VALID`, `2.843` anomali) (`PASS`)
  - Seluruh 6 tabel dimensi (`846` baris total) & 4 view `mart.*`: **`PASS`** (seluruh 9 pemeriksaan `reconciliation.sql` berstatus `PASS`).
