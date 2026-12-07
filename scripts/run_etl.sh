#!/usr/bin/env bash
# ============================================================================
# scripts/run_etl.sh
# Menjalankan pipeline ETL standalone Pacifica DW beserta rekonsiliasi VL-09.
# ============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -x "$PROJECT_ROOT/.venv/Scripts/python.exe" ]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/Scripts/python.exe"
elif [ -x "$PROJECT_ROOT/.venv/bin/python" ]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
else
    PYTHON_BIN="python3"
fi

echo "[ETL] Menjalankan pipeline ETL Pacifica DW menggunakan: $PYTHON_BIN"
cd "$PROJECT_ROOT"
"$PYTHON_BIN" etl/run_pipeline.py
echo "[ETL] Pipeline selesai dan lulus seluruh pemeriksaan rekonsiliasi."
