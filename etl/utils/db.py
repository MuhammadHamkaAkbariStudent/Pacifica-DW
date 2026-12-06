"""Utilitas koneksi PostgreSQL berbasis RBAC (.env) dan helper bulk insert."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence

import psycopg2
from dotenv import load_dotenv
from psycopg2 import extras, sql

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _require_env(var_name: str) -> str:
    val = os.getenv(var_name, "").strip()
    if not val:
        raise RuntimeError(f"Variabel environment wajib '{var_name}' tidak ditemukan di .env")
    return val


def get_connection(role: str = "role_etl_pipeline") -> psycopg2.extensions.connection:
    """Membuka koneksi PostgreSQL sesuai role teknis RBAC."""
    role_pw_map = {
        "role_etl_pipeline": "ETL_PIPELINE_PW",
        "role_data_analyst": "DATA_ANALYST_PW",
        "role_bi_viewer": "BI_VIEWER_PW",
        "role_dba": "DBA_PW",
    }
    if role not in role_pw_map:
        raise ValueError(f"Role tidak dikenal: {role}. Pilihan valid: {list(role_pw_map)}")

    host = os.getenv("POSTGRES_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port = int(os.getenv("POSTGRES_PORT", "5432").strip() or "5432")
    dbname = _require_env("POSTGRES_DB")
    password = _require_env(role_pw_map[role])

    return psycopg2.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=role,
        password=password,
    )


def get_etl_connection() -> psycopg2.extensions.connection:
    """Membuka koneksi khusus proses ETL (role_etl_pipeline)."""
    return get_connection("role_etl_pipeline")


def bulk_insert(
    cur: psycopg2.extensions.cursor,
    schema_name: str,
    table_name: str,
    columns: Sequence[str],
    rows: Sequence[Sequence[Any]],
    page_size: int = 5000,
) -> int:
    """Melakukan bulk INSERT cepat dan aman menggunakan psycopg2.extras.execute_values."""
    if not rows:
        return 0

    col_identifiers = sql.SQL(", ").join(sql.Identifier(c) for c in columns)
    query = sql.SQL("INSERT INTO {schema}.{table} ({cols}) VALUES %s").format(
        schema=sql.Identifier(schema_name),
        table=sql.Identifier(table_name),
        cols=col_identifiers,
    )
    extras.execute_values(cur, query.as_string(cur), rows, page_size=page_size)
    return len(rows)
