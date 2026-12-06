"""Pencatat eksekusi task ETL ke tabel audit.etl_run_log."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from etl.utils.db import get_etl_connection
from etl.utils.logger import get_logger

logger = get_logger("pacifica_etl.audit")


@dataclass
class TaskMetrics:
    """Menyimpan metrik baris yang diproses selama satu task ETL."""

    rows_read: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0


@contextmanager
def audit_task(
    run_id: str,
    task_name: str,
    dag_id: str = "standalone_etl",
) -> Iterator[TaskMetrics]:
    """Mencatat awal dan akhir eksekusi task ke audit.etl_run_log secara terisolasi.

    Menggunakan koneksi autocommit tersendiri agar status FAILED tetap tercatat
    walaupun transaksi data utama mengalami rollback.
    """
    metrics = TaskMetrics()
    audit_conn = get_etl_connection()
    audit_conn.autocommit = True
    log_id: int | None = None

    try:
        with audit_conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit.etl_run_log (run_id, dag_id, task_name, status)
                VALUES (%s, %s, %s, 'RUNNING')
                RETURNING log_id;
                """,
                (run_id, dag_id, task_name),
            )
            log_id = cur.fetchone()[0]

        logger.info("[START] run_id=%s | task=%s", run_id, task_name)
        yield metrics

        with audit_conn.cursor() as cur:
            cur.execute(
                """
                UPDATE audit.etl_run_log
                SET finished_at   = CURRENT_TIMESTAMP,
                    status        = 'SUCCESS',
                    rows_read     = %s,
                    rows_loaded   = %s,
                    rows_rejected = %s
                WHERE log_id = %s;
                """,
                (metrics.rows_read, metrics.rows_loaded, metrics.rows_rejected, log_id),
            )
        logger.info(
            "[DONE]  run_id=%s | task=%s | read=%d loaded=%d rejected=%d",
            run_id,
            task_name,
            metrics.rows_read,
            metrics.rows_loaded,
            metrics.rows_rejected,
        )
    except Exception as exc:
        if log_id is not None:
            with audit_conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE audit.etl_run_log
                    SET finished_at   = CURRENT_TIMESTAMP,
                        status        = 'FAILED',
                        rows_read     = %s,
                        rows_loaded   = %s,
                        rows_rejected = %s,
                        error_message = %s
                    WHERE log_id = %s;
                    """,
                    (
                        metrics.rows_read,
                        metrics.rows_loaded,
                        metrics.rows_rejected,
                        str(exc)[:2000],
                        log_id,
                    ),
                )
        logger.error("[FAIL]  run_id=%s | task=%s | error=%s", run_id, task_name, exc)
        raise
    finally:
        audit_conn.close()
