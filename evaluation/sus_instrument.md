# Instrumen Evaluasi Usability — System Usability Scale (SUS)

Dokumen ini memuat panduan pelaksanaan evaluasi ketergunaan (_usability testing_) untuk **Dashboard Analitik Pacifica Retail BI** menggunakan instrumen baku **System Usability Scale (SUS)** (John Brooke, 1996) dengan target **minimal 10 responden**.

---

## 1. Identitas Responden, Saringan Kelayakan, & Persetujuan

Sebelum mengakses skenario tugas dan kuesioner SUS (mis. melalui Google Form), setiap responden mengisi bagian identitas & persetujuan berikut:

1. **Kode Responden (`respondent_id`):** Kode anonim yang dialokasikan peneliti (`R01`, `R02`, ..., `R12+`).
2. **Saringan Usia Minimal 18 Tahun:** Pertanyaan kelayakan (`Ya` / `Tidak`). Hanya responden yang menjawab `Ya` yang diikutsertakan dalam analisis.
3. **Status / Kategori Responden (`role_category`):** Klasifikasi latar belakang responden (`Mahasiswa TI` atau `Mahasiswa Non-TI`, maupun kategori peran domain seperti `Manajer Ritel` / `Analis Data` bila relevan).
4. **Persetujuan Partisipasi (_Informed Consent_):** Kotak centang wajib (_"Saya bersedia berpartisipasi dalam evaluasi ini"_) yang menyatakan partisipasi bersifat sukarela dan data digunakan semata-mata untuk keperluan akademik.

---

## 2. Protokol & Skenario Tugas Responden (10–15 Menit)

Sebelum mengisi kuesioner 10 butir SUS, mintalah setiap responden menjalankan **5 skenario tugas singkat** pada dashboard (melalui tautan publik Streamlit Cloud `https://<nama-app>.streamlit.app` atau lokal `http://localhost:8501`):

1. **Tugas 1 — Pemeriksaan KPI Eksekutif & Mata Uang (`Ringkasan Eksekutif`):**
   - Temukan total pendapatan ritel dan total faktur transaksi sepanjang 797 hari operasi.
   - Ubah tampilan mata uang di sidebar dari `USD ($)` ke `IDR (Rp)`, amati perubahan angka KPI, lalu klik tombol **Reset Semua Filter**.
2. **Tugas 2 — Eksplorasi Tren & Drill-Down Kategori (`1. Kinerja Penjualan`):**
   - Filter transaksi khusus tahun `2022`, jalankan **Animasi Pergerakan Bulanan Kategori**, lalu lakukan _drill-down_ pada kategori `Clothing` untuk melihat metode pembayaran dan kelompok usia dominannya.
3. **Tugas 3 — Evaluasi Hari Libur & Simulasi Promo (`2. Hari Libur & Akhir Pekan`):**
   - Bandingkan **rata-rata omzet per hari** antara `Non-Holiday` dan `National Holiday`.
   - Gunakan slider **Mini What-If Simulator** untuk melihat estimasi tambahan omzet apabila rata-rata penjualan hari libur naik `+20%`.
4. **Tugas 4 — Transparansi Data Iklan Sintetis & Filter Anomali (`3. Segmen Lintas Kanal`):**
   - Identifikasi peringatan data iklan sintetis, amati jumlah baris anomali iklan, lalu ubah toggle cakupan dari **Semua Data (`10.000` user)** ke **Hanya Data Valid (`7.157` user)** dan perhatikan perubahan matriks 12 pita engagement.
5. **Tugas 5 — Ekspor Ringkasan Data:**
   - Unduh salah satu tabel ringkasan hasil filter ke berkas `.csv` menggunakan tombol unduh di bagian bawah halaman.

---

## 3. Kuesioner 10 Pernyataan Standar SUS

Petunjuk bagi responden: Berikan nilai **1 sampai 5** untuk setiap pernyataan berikut berdasarkan pengalaman Anda menggunakan dashboard:

- `1` = **Sangat Tidak Setuju** (_Strongly Disagree_)
- `2` = **Tidak Setuju** (_Disagree_)
- `3` = **Netral** (_Neutral_)
- `4` = **Setuju** (_Agree_)
- `5` = **Sangat Setuju** (_Strongly Agree_)

| Kode  | Arah Item        | Pernyataan (Bahasa Indonesia)                                                                                      | Pernyataan Asli (Brooke, 1996)                                                               |
| ----- | ---------------- | ------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| `q1`  | Positif (Ganjil) | Saya rasa saya akan sering menggunakan dashboard ini untuk memantau kinerja bisnis.                                | _I think that I would like to use this system frequently._                                   |
| `q2`  | Negatif (Genap)  | Saya merasa dashboard ini terlalu rumit padahal seharusnya bisa lebih sederhana.                                   | _I found the system unnecessarily complex._                                                  |
| `q3`  | Positif (Ganjil) | Saya merasa dashboard ini mudah digunakan.                                                                         | _I thought the system was easy to use._                                                      |
| `q4`  | Negatif (Genap)  | Saya rasa saya membutuhkan bantuan staf teknis untuk dapat menggunakan dashboard ini.                              | _I think that I would need the support of a technical person to be able to use this system._ |
| `q5`  | Positif (Ganjil) | Saya menemukan berbagai fitur (filter, grafik, drill-down, simulator) pada dashboard ini terintegrasi dengan baik. | _I found the various functions in this system were well integrated._                         |
| `q6`  | Negatif (Genap)  | Saya merasa terlalu banyak ketidakkonsistenan tampilan atau interaksi di dalam dashboard ini.                      | _I thought there was too much inconsistency in this system._                                 |
| `q7`  | Positif (Ganjil) | Saya membayangkan kebanyakan orang akan dapat belajar menggunakan dashboard ini dengan sangat cepat.               | _I would imagine that most people would learn to use this system very quickly._              |
| `q8`  | Negatif (Genap)  | Saya merasa dashboard ini sangat kaku atau merepotkan ketika digunakan.                                            | _I found the system very cumbersome to use._                                                 |
| `q9`  | Positif (Ganjil) | Saya merasa sangat percaya diri saat menavigasi dan membaca informasi di dashboard ini.                            | _I felt very confident using the system._                                                    |
| `q10` | Negatif (Genap)  | Saya perlu mempelajari banyak hal terlebih dahulu sebelum dapat mulai menggunakan dashboard ini.                   | _I needed to learn a lot of things before I could get going with this system._               |

---

## 4. Masukan Kualitatif & Metode Perhitungan Skor

1. **Masukan Kualitatif (Opsional):** Pada bagian akhir kuesioner, responden dapat menuliskan kendala atau saran perbaikan antarmuka dashboard (_"Kendala atau Saran Perbaikan (Opsional)"_), yang dicatat pada kolom `notes`.
2. Salin `evaluation/sus_responses_template.csv` menjadi `evaluation/sus_responses.csv` dan masukkan jawaban asli responden anonim (`R01`, `R02`, ..., `R10+`) beserta kategori responden (`Mahasiswa TI`, `Mahasiswa Non-TI`, dll.) serta kolom `notes` — atau gunakan langsung berkas CSV hasil ekspor Google Form pada `evaluation/compute_sus.py`.
3. Rumus perhitungan resmi SUS per responden:
   - Pernyataan ganjil (`q1, q3, q5, q7, q9`): $\text{kontribusi}_i = x_i - 1$
   - Pernyataan genap (`q2, q4, q6, q8, q10`): $\text{kontribusi}_i = 5 - x_i$
   - $\text{Skor SUS} = 2{,}5 \times \sum_{i=1}^{10} \text{kontribusi}_i$ (rentang `0` s.d. `100`).
4. Jalankan skrip kalkulasi otomatis:
   ```bash
   python evaluation/compute_sus.py --input evaluation/sus_responses.csv --output-md evaluation/sus_report.md
   ```
5. Acuan interpretasi rata-rata skor SUS (Bangor et al., 2009; Sauro & Lewis, 2016):
   - **Acceptability:** `< 50.0` (_Not Acceptable_), `50.0 – 67.9` (_Marginal_), **`>= 68.0` (_Acceptable / Di Atas Rata-rata Industri_)**.
   - **Adjective Rating:** `< 25.0` (_Worst Imaginable_), `25.0 – 51.6` (_Poor_), `51.7 – 71.0` (_OK_), `71.1 – 80.7` (_Good_), `80.8 – 84.0` (_Excellent_), `> 84.0` (_Best Imaginable_).
