"""DAG Apache Airflow: dw_initial_load

Orkestrasi initial load / full refresh idempotent Data Warehouse Pacifica Retail:
  extract_all (4 task paralel)
    -> transform_and_validate
    -> load_dimensions
    -> load_facts
    -> reconcile_dw
    -> verify_marts

Konfigurasi:
- schedule=None (manual trigger)
- catchup=False
- retries=3 (task API hari libur memakai exponential backoff)
- Seluruh eksekusi task tercatat ke audit.etl_run_log dengan dag_id='dw_initial_load'.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.utils.task_group import TaskGroup

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DAG_ID = "dw_initial_load"


def _resolve_run_id(context: dict[str, Any]) -> str:
    raw_id = str(context.get("run_id") or "manual_airflow_run")
    return raw_id[:64]


def _task_extract_sales(**context: Any) -> None:
    from etl.extract.excel_extractor import extract_sales_excel
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "extract_sales_excel", dag_id=DAG_ID) as m:
            with conn:
                r, l = extract_sales_excel(conn)
            m.rows_read = r
            m.rows_loaded = l
    finally:
        conn.close()


def _task_extract_customer(**context: Any) -> None:
    from etl.extract.excel_extractor import extract_customer_excel
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "extract_customer_excel", dag_id=DAG_ID) as m:
            with conn:
                r, l = extract_customer_excel(conn)
            m.rows_read = r
            m.rows_loaded = l
    finally:
        conn.close()


def _task_extract_ads(**context: Any) -> None:
    from etl.extract.csv_extractor import extract_ads_csv
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "extract_ads_csv", dag_id=DAG_ID) as m:
            with conn:
                r, l = extract_ads_csv(conn)
            m.rows_read = r
            m.rows_loaded = l
    finally:
        conn.close()


def _task_extract_holidays(**context: Any) -> None:
    from etl.extract.holiday_api_extractor import extract_public_holidays
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "extract_public_holidays", dag_id=DAG_ID) as m:
            with conn:
                r, l = extract_public_holidays(conn)
            m.rows_read = r
            m.rows_loaded = l
    finally:
        conn.close()


def _task_transform_and_validate(**context: Any) -> None:
    from etl.transform.validator import run_transform_stage
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "transform_and_validate", dag_id=DAG_ID) as m:
            with conn:
                t_read, t_loaded, t_rejected = run_transform_stage(conn, run_id=run_id)
            m.rows_read = t_read
            m.rows_loaded = t_loaded
            m.rows_rejected = t_rejected
    finally:
        conn.close()


def _task_load_dimensions(**context: Any) -> None:
    from etl.load.load_dimensions import load_all_dimensions
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "load_dimensions", dag_id=DAG_ID) as m:
            with conn:
                d_read, d_loaded = load_all_dimensions(conn)
            m.rows_read = d_read
            m.rows_loaded = d_loaded
    finally:
        conn.close()


def _task_load_facts(**context: Any) -> None:
    from etl.load.load_facts import load_all_facts
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "load_facts", dag_id=DAG_ID) as m:
            with conn:
                f_read, f_loaded = load_all_facts(conn)
            m.rows_read = f_read
            m.rows_loaded = f_loaded
    finally:
        conn.close()


def _task_reconcile_dw(**context: Any) -> None:
    from etl.run_pipeline import reconcile_dw
    from etl.utils.audit import audit_task
    from etl.utils.db import get_etl_connection

    run_id = _resolve_run_id(context)
    conn = get_etl_connection()
    try:
        with audit_task(run_id, "reconcile_dw", dag_id=DAG_ID) as m:
            summary = reconcile_dw(conn)
            m.rows_read = summary["fact_sales_rows"] + summary["fact_marketing_rows"]
            m.rows_loaded = m.rows_read
    finally:
        conn.close()


def _task_verify_marts(**context: Any) -> None:
    from etl.run_pipeline import EXPECTED_DAILY_ROWS, EXPECTED_SALES_ROWS, verify_marts
    from etl.utils.audit import audit_task

    run_id = _resolve_run_id(context)
    with audit_task(run_id, "verify_marts", dag_id=DAG_ID) as m:
        verify_marts()
        m.rows_read = EXPECTED_SALES_ROWS + EXPECTED_DAILY_ROWS + 16
        m.rows_loaded = m.rows_read


default_args = {
    "owner": "pacifica_data_engineering",
    "depends_on_past": False,
    "retries": 3,
    "retry_delay": timedelta(seconds=15),
}

with DAG(
    dag_id=DAG_ID,
    description="Initial load & full refresh idempotent Data Warehouse Pacifica Retail",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["pacifica-dw", "initial-load", "kimball-galaxy"],
) as dag:
    with TaskGroup(group_id="extract_all", tooltip="Ekstraksi paralel 4 sumber data ke schema raw") as extract_all:
        extract_sales = PythonOperator(
            task_id="extract_sales_excel",
            python_callable=_task_extract_sales,
        )
        extract_customer = PythonOperator(
            task_id="extract_customer_excel",
            python_callable=_task_extract_customer,
        )
        extract_ads = PythonOperator(
            task_id="extract_ads_csv",
            python_callable=_task_extract_ads,
        )
        extract_holidays = PythonOperator(
            task_id="extract_public_holidays",
            python_callable=_task_extract_holidays,
            retry_exponential_backoff=True,
            retry_delay=timedelta(seconds=10),
            max_retry_delay=timedelta(minutes=2),
        )

    transform_and_validate = PythonOperator(
        task_id="transform_and_validate",
        python_callable=_task_transform_and_validate,
    )

    load_dimensions = PythonOperator(
        task_id="load_dimensions",
        python_callable=_task_load_dimensions,
    )

    load_facts = PythonOperator(
        task_id="load_facts",
        python_callable=_task_load_facts,
    )

    reconcile_dw_task = PythonOperator(
        task_id="reconcile_dw",
        python_callable=_task_reconcile_dw,
    )

    verify_marts_task = PythonOperator(
        task_id="verify_marts",
        python_callable=_task_verify_marts,
    )

    (
        extract_all
        >> transform_and_validate
        >> load_dimensions
        >> load_facts
        >> reconcile_dw_task
        >> verify_marts_task
    )
