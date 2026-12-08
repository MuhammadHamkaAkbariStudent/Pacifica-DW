"""Pengujian unit untuk modul evaluasi SUS, line-ending LF skrip shell, dan struktur DAG Airflow."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from evaluation.compute_sus import (
    classify_sus_score,
    compute_individual_sus,
    evaluate_sus_csv,
    format_markdown_report,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_compute_individual_sus_extremes_and_midpoint() -> None:
    # Jawaban terbaik (semua ganjil=5, semua genap=1) -> 100.0
    assert compute_individual_sus([5, 1, 5, 1, 5, 1, 5, 1, 5, 1]) == 100.0
    # Jawaban terburuk (semua ganjil=1, semua genap=5) -> 0.0
    assert compute_individual_sus([1, 5, 1, 5, 1, 5, 1, 5, 1, 5]) == 0.0
    # Semua netral (3) -> 50.0
    assert compute_individual_sus([3, 3, 3, 3, 3, 3, 3, 3, 3, 3]) == 50.0


def test_compute_individual_sus_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        compute_individual_sus([5, 1, 5])
    with pytest.raises(ValueError):
        compute_individual_sus([6, 1, 5, 1, 5, 1, 5, 1, 5, 1])
    with pytest.raises(ValueError):
        compute_individual_sus([0, 1, 5, 1, 5, 1, 5, 1, 5, 1])


def test_evaluate_sus_csv_with_10_dummy_respondents(tmp_path: Path) -> None:
    csv_file = tmp_path / "dummy_sus.csv"
    header = "respondent_id,role_category,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10,notes\n"
    rows = [
        "R01,Manajer Ritel,5,1,5,1,4,2,5,1,5,1,Navigasi sangat jelas",
        "R02,Manajer Ritel,4,2,5,2,4,2,4,2,4,2,Filter mudah",
        "R03,Analis Data,5,1,4,1,5,1,5,1,5,2,Rekonsiliasi transparan",
        "R04,Analis Data,4,2,4,2,4,2,5,2,4,2,Heatmap informatif",
        "R05,Staf Operasional,4,2,5,2,4,1,4,2,4,2,Reset filter membantu",
        "R06,Staf Operasional,5,2,4,2,4,2,5,1,4,2,Simulator mudah dipakai",
        "R07,Manajer Pemasaran,4,1,4,2,5,2,4,2,5,1,Disclaimer iklan jelas",
        "R08,Manajer Pemasaran,5,2,5,1,4,2,4,2,4,2,Toggle anomali berguna",
        "R09,Eksekutif,5,1,5,2,5,1,5,1,5,1,KPI ringkas",
        "R10,Analis Bisnis,4,2,4,2,4,2,4,2,4,2,Konsisten",
    ]
    csv_file.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")

    summary = evaluate_sus_csv(csv_file)
    assert summary.respondent_count == 10
    assert summary.meets_minimum_10_respondents is True
    assert 75.0 <= summary.mean_score <= 95.0
    assert summary.acceptability == "Acceptable"
    assert summary.grade in {"A", "B"}

    md = format_markdown_report(summary)
    assert "Ringkasan Hasil Evaluasi System Usability Scale" in md
    assert "`R01`" in md and "`R10`" in md


def test_sus_template_is_clean_and_empty() -> None:
    """Template CSV SUS tidak boleh berisi data responden fiktif."""
    tpl = PROJECT_ROOT / "evaluation" / "sus_responses_template.csv"
    assert tpl.exists()
    lines = [ln.strip() for ln in tpl.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 1
    assert lines[0] == "respondent_id,role_category,q1,q2,q3,q4,q5,q6,q7,q8,q9,q10,notes"

    with pytest.raises(ValueError, match="belum berisi data responden"):
        evaluate_sus_csv(tpl)


def test_evaluate_google_form_csv_export_and_age_filter(tmp_path: Path) -> None:
    """Memastikan ekspor CSV langsung dari Google Form dipetakan dengan benar."""
    csv_file = tmp_path / "gform_sus.csv"
    header = (
        "Timestamp,Kode Responden,Apakah usia Anda saat ini minimal 18 tahun?,"
        "Apa status Anda sebagai mahasiswa?,Persetujuan Partisipasi,"
        "[q1] Saya rasa saya akan sering menggunakan dashboard ini untuk memantau kinerja bisnis.,"
        "[q2] Saya merasa dashboard ini terlalu rumit padahal seharusnya bisa lebih sederhana.,"
        "[q3] Saya merasa dashboard ini mudah digunakan.,"
        "[q4] Saya rasa saya membutuhkan bantuan staf teknis untuk dapat menggunakan dashboard ini.,"
        '"[q5] Saya menemukan berbagai fitur (filter, grafik, drill-down, simulator) pada dashboard ini terintegrasi dengan baik.",'
        "[q6] Saya merasa terlalu banyak ketidakkonsistenan tampilan atau interaksi di dalam dashboard ini.,"
        "[q7] Saya membayangkan kebanyakan orang akan dapat belajar menggunakan dashboard ini dengan sangat cepat.,"
        "[q8] Saya merasa dashboard ini sangat kaku atau merepotkan ketika digunakan.,"
        "[q9] Saya merasa sangat percaya diri saat menavigasi dan membaca informasi di dashboard ini.,"
        "[q10] Saya perlu mempelajari banyak hal terlebih dahulu sebelum dapat mulai menggunakan dashboard ini.,"
        "Kendala atau Saran Perbaikan (Opsional)\n"
    )
    rows = [
        "2026-12-08 10:00:00,R01,Ya,Mahasiswa TI,Saya bersedia,5,1,5,1,5,1,5,1,5,1,Sudah sangat jelas",
        "2026-12-08 10:05:00,R02,Tidak,Mahasiswa Non-TI,Saya bersedia,1,5,1,5,1,5,1,5,1,5,Di bawah 18 tahun",
    ]
    csv_file.write_text(header + "\n".join(rows) + "\n", encoding="utf-8")

    summary = evaluate_sus_csv(csv_file)
    assert summary.respondent_count == 1
    assert summary.mean_score == 100.0
    assert summary.respondents[0].respondent_id == "R01"
    assert summary.respondents[0].role_category == "Mahasiswa TI"
    assert summary.respondents[0].notes == "Sudah sangat jelas"


def test_shell_scripts_use_pure_lf_line_endings() -> None:
    """Seluruh skrip scripts/*.sh wajib menggunakan line-ending LF (tanpa CRLF)."""
    scripts_dir = PROJECT_ROOT / "scripts"
    expected = {"run_etl.sh", "backup_pg.sh", "restore_pg.sh"}
    found = {p.name for p in scripts_dir.glob("*.sh")}
    assert expected.issubset(found)

    for name in expected:
        raw_bytes = (scripts_dir / name).read_bytes()
        assert b"\r\n" not in raw_bytes, f"CRLF terdeteksi pada scripts/{name}"
        assert raw_bytes.startswith(b"#!/usr/bin/env bash\n")


def test_airflow_dag_syntax_and_required_tasks() -> None:
    """Validasi sintaks dan kelengkapan task pada airflow/dags/dw_initial_load.py."""
    dag_path = PROJECT_ROOT / "airflow" / "dags" / "dw_initial_load.py"
    assert dag_path.exists()
    source = dag_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(dag_path))
    assert tree is not None

    for required_token in [
        "dw_initial_load",
        "schedule=None",
        "extract_all",
        "extract_sales_excel",
        "extract_customer_excel",
        "extract_ads_csv",
        "extract_public_holidays",
        "retry_exponential_backoff=True",
        "transform_and_validate",
        "load_dimensions",
        "load_facts",
        "reconcile_dw",
        "verify_marts",
    ]:
        assert required_token in source, f"Token wajib {required_token!r} tidak ditemukan pada DAG"
