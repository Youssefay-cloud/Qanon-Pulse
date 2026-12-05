from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

PY = "/home/airflow/pipeline-venv/bin/python"
PROJECT = "/home/airflow/project"
DBT = "/home/airflow/pipeline-venv/bin/dbt"
DBT_DIR = "/home/airflow/project/dbt"


def transform_task(module: str) -> BashOperator:
    """One task per transform script: python -m transform.<module>"""
    return BashOperator(
        task_id=module,
        bash_command=f"cd {PROJECT} && {PY} -m transform.{module}",
    )


with DAG(
    dag_id="qanun_pulse_pipeline",
    description="Load laws and seed, split articles, build and test the warehouse, compute metrics",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=1)},
    tags=["qanun-pulse"],
) as dag:
    ingest = BashOperator(
        task_id="ingest",
        bash_command=f"cd {PROJECT}/ingestion && {PY} ingest.py",
    )

    ingest_seed = BashOperator(
        task_id="ingest_seed",
        bash_command=(
            f"cd {PROJECT} && SEED_DIR=/data/seed {PY} ingestion/ingest_seed.py"
        ),
    )

    split_articles = transform_task("split_articles")

    build_warehouse = BashOperator(
        task_id="build_warehouse",
        bash_command=(
            f"cd {PROJECT} && {DBT} build "
            f"--project-dir {DBT_DIR} --profiles-dir {DBT_DIR}"
        ),
    )

    metrics_structure = transform_task("metrics_structure")
    metrics_text = transform_task("metrics_text")
    metrics_terms = transform_task("metrics_terms")

    export_dashboard_data = transform_task("export_dashboard_data")

    [ingest, ingest_seed] >> split_articles >> build_warehouse
    build_warehouse >> [metrics_structure, metrics_text, metrics_terms]
    [metrics_structure, metrics_text, metrics_terms] >> export_dashboard_data