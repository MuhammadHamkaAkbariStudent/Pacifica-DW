"""Kalkulator skor System Usability Scale (SUS) beserta ringkasan statistik & interpretasi grade.

Contoh penggunaan:
    python evaluation/compute_sus.py --input evaluation/sus_responses.csv --output-md evaluation/sus_summary.md
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

QUESTION_COLS = [f"q{i}" for i in range(1, 11)]


@dataclass
class RespondentScore:
    respondent_id: str
    role_category: str
    raw_answers: list[int]
    sus_score: float
    notes: str = ""


@dataclass
class SusSummary:
    respondent_count: int
    meets_minimum_10_respondents: bool
    mean_score: float
    median_score: float
    stdev_score: float
    min_score: float
    max_score: float
    acceptability: str
    grade: str
    adjective_rating: str
    respondents: list[RespondentScore]


def compute_individual_sus(answers: Sequence[int]) -> float:
    """Menghitung skor SUS (0..100) untuk 1 responden dari 10 jawaban skala Likert (1..5)."""
    if len(answers) != 10:
        raise ValueError(f"SUS wajib terdiri atas tepat 10 jawaban (q1..q10), diterima: {len(answers)}")

    total_points = 0
    for idx, val in enumerate(answers, start=1):
        if not isinstance(val, int) or isinstance(val, bool) or not (1 <= val <= 5):
            raise ValueError(f"Jawaban q{idx} harus bilangan bulat 1..5, diterima: {val!r}")
        if idx % 2 == 1:
            total_points += val - 1
        else:
            total_points += 5 - val

    return round(total_points * 2.5, 2)


def classify_sus_score(score: float) -> tuple[str, str, str]:
    """Mengembalikan (acceptability, letter_grade, adjective_rating) menurut Bangor & Sauro-Lewis."""
    if score >= 68.0:
        acceptability = "Acceptable"
    elif score >= 50.0:
        acceptability = "Marginal"
    else:
        acceptability = "Not Acceptable"

    if score >= 80.3:
        grade = "A"
    elif score >= 74.0:
        grade = "B"
    elif score >= 68.0:
        grade = "C"
    elif score >= 51.0:
        grade = "D"
    else:
        grade = "F"

    if score > 84.0:
        adjective = "Best Imaginable"
    elif score >= 80.8:
        adjective = "Excellent"
    elif score >= 71.1:
        adjective = "Good"
    elif score >= 51.7:
        adjective = "OK"
    elif score >= 25.0:
        adjective = "Poor"
    else:
        adjective = "Worst Imaginable"

    return acceptability, grade, adjective


def _resolve_column_mapping(fieldnames: Sequence[str]) -> dict[str, str]:
    """Memetakan header CSV standar maupun ekspor Google Form ke nama kolom kanonik."""
    if "respondent_id" in fieldnames and all(c in fieldnames for c in QUESTION_COLS):
        return {
            "respondent_id": "respondent_id",
            "role_category": "role_category" if "role_category" in fieldnames else "",
            "notes": "notes" if "notes" in fieldnames else "",
            "age_filter": "",
            **{c: c for c in QUESTION_COLS},
        }

    mapping: dict[str, str] = {}
    for col in fieldnames:
        norm = col.strip()
        lower = norm.lower()
        if lower == "kode responden":
            mapping["respondent_id"] = col
        elif "status anda sebagai mahasiswa" in lower:
            mapping["role_category"] = col
        elif "minimal 18 tahun" in lower:
            mapping["age_filter"] = col
        elif lower.startswith("kendala atau saran"):
            mapping["notes"] = col
        else:
            for qcol in QUESTION_COLS:
                if lower.startswith(f"[{qcol}]") or lower == qcol:
                    mapping[qcol] = col
                    break

    missing = [c for c in ["respondent_id", *QUESTION_COLS] if c not in mapping]
    if missing:
        raise ValueError(f"Kolom wajib hilang pada CSV SUS: {missing}")
    return mapping


def evaluate_sus_csv(csv_path: Path, include_all_ages: bool = False) -> SusSummary:
    """Membaca berkas CSV responden dan menghitung ringkasan statistik SUS."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Berkas CSV SUS tidak ditemukan: {csv_path}")

    respondents: list[RespondentScore] = []
    seen_ids: set[str] = set()

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"Header CSV kosong pada {csv_path}")
        col_map = _resolve_column_mapping(reader.fieldnames)

        for row_num, row in enumerate(reader, start=2):
            rid = (row.get(col_map["respondent_id"]) or "").strip()
            if not rid:
                continue
            age_col = col_map.get("age_filter", "")
            if not include_all_ages and age_col and (row.get(age_col) or "").strip().lower() == "tidak":
                continue
            if rid in seen_ids:
                raise ValueError(f"Duplikat respondent_id '{rid}' pada baris {row_num}")
            seen_ids.add(rid)

            try:
                answers = [int(str(row[col_map[col]]).strip()) for col in QUESTION_COLS]
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Nilai non-integer pada responden '{rid}' (baris {row_num}): {exc}") from exc

            role_col = col_map.get("role_category", "")
            notes_col = col_map.get("notes", "")
            score = compute_individual_sus(answers)
            respondents.append(
                RespondentScore(
                    respondent_id=rid,
                    role_category=(row.get(role_col) or "Unspecified").strip() if role_col else "Unspecified",
                    raw_answers=answers,
                    sus_score=score,
                    notes=(row.get(notes_col) or "").strip() if notes_col else "",
                )
            )

    if not respondents:
        raise ValueError(
            f"Berkas {csv_path.name} belum berisi data responden. "
            "Isi minimal 1 responden (target evaluasi >= 10 responden)."
        )

    scores = [r.sus_score for r in respondents]
    mean_val = round(statistics.fmean(scores), 2)
    median_val = round(statistics.median(scores), 2)
    stdev_val = round(statistics.stdev(scores), 2) if len(scores) >= 2 else 0.0
    acceptability, grade, adjective = classify_sus_score(mean_val)

    return SusSummary(
        respondent_count=len(respondents),
        meets_minimum_10_respondents=len(respondents) >= 10,
        mean_score=mean_val,
        median_score=median_val,
        stdev_score=stdev_val,
        min_score=min(scores),
        max_score=max(scores),
        acceptability=acceptability,
        grade=grade,
        adjective_rating=adjective,
        respondents=respondents,
    )


def format_markdown_report(summary: SusSummary) -> str:
    """Menyusun laporan ringkas Markdown siap pakai untuk dokumentasi evaluasi proyek."""
    sample_flag = (
        "Memenuhi target (>= 10 responden)"
        if summary.meets_minimum_10_respondents
        else f"Belum memenuhi target minimum 10 responden (saat ini {summary.respondent_count})"
    )
    lines = [
        "# Ringkasan Hasil Evaluasi System Usability Scale (SUS)",
        "",
        "## 1. Statistik Agregat",
        "",
        "| Metrik | Nilai |",
        "| --- | --- |",
        f"| Jumlah Responden (`n`) | **{summary.respondent_count}** ({sample_flag}) |",
        f"| Rata-rata Skor SUS (*Mean*) | **{summary.mean_score:.2f} / 100** |",
        f"| Median Skor SUS | `{summary.median_score:.2f}` |",
        f"| Simpangan Baku (*Std Dev*) | `{summary.stdev_score:.2f}` |",
        f"| Rentang Skor (*Min – Max*) | `{summary.min_score:.2f} – {summary.max_score:.2f}` |",
        f"| Status Kelayakan (*Acceptability*) | **{summary.acceptability}** |",
        f"| Kategori Nilai (*Grade*) | **{summary.grade}** |",
        f"| Peringkat Adjektiva (*Adjective Rating*) | **{summary.adjective_rating}** |",
        "",
        "## 2. Rincian Skor per Responden Anonim",
        "",
        "| ID Responden | Kategori Peran | Skor SUS | Catatan |",
        "| --- | --- | --- | --- |",
    ]
    for r in summary.respondents:
        note = r.notes if r.notes else "-"
        lines.append(f"| `{r.respondent_id}` | {r.role_category} | **{r.sus_score:.2f}** | {note} |")

    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Hitung skor evaluasi System Usability Scale (SUS).")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path(__file__).resolve().parent / "sus_responses.csv",
        help="Path berkas CSV jawaban responden SUS.",
    )
    parser.add_argument(
        "--output-md",
        type=Path,
        default=None,
        help="Opsional: simpan laporan tabel Markdown ke path ini.",
    )
    parser.add_argument(
        "--output-json",
        type=Path,
        default=None,
        help="Opsional: simpan hasil perhitungan JSON ke path ini.",
    )
    parser.add_argument(
        "--include-all-ages",
        action="store_true",
        help="Sertakan semua responden meskipun kolom saringan usia bernilai 'Tidak'.",
    )
    args = parser.parse_args()

    summary = evaluate_sus_csv(args.input, include_all_ages=args.include_all_ages)
    report_md = format_markdown_report(summary)
    print(report_md)

    if args.output_md:
        args.output_md.write_text(report_md, encoding="utf-8")
    if args.output_json:
        args.output_json.write_text(
            json.dumps(asdict(summary), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
