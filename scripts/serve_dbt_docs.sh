#!/usr/bin/env bash
# Generate the dbt docs site (lineage, compiled SQL, tests) and serve it on
# http://localhost:8082 through the `docs` Compose profile.
set -euo pipefail
cd "$(dirname "$0")/.."

# Git Bash finds Docker Desktop's WSL launcher first; on Windows use docker.exe.
if command -v docker.exe >/dev/null 2>&1; then
  DOCKER=docker.exe
else
  DOCKER=docker
fi

"$DOCKER" compose up -d db airflow

echo "Generating dbt docs (manifest + catalog)..."
"$DOCKER" compose exec -T airflow \
  /home/airflow/pipeline-venv/bin/dbt docs generate \
  --project-dir /home/airflow/project/dbt \
  --profiles-dir /home/airflow/project/dbt

"$DOCKER" compose --profile docs up -d dbt-docs

echo "dbt docs: http://localhost:8082"
