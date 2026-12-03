# Qanun Pulse

Qanun Pulse collects the text of Egyptian laws, cleans and normalizes the Arabic text, and computes simple, explainable metrics: how long articles are, how dense the sentences are, which laws change most, and which legal terms appear for the first time. Results are explored in an interactive Streamlit dashboard.

**Local-first.** This repository runs entirely on a laptop with Docker Compose. Hosted deployment is maintained separately.

## Architecture

![Architecture](Archeticture.jpg)

| Layer | Purpose | Tables / files |
|---|---|---|
| Raw | Data exactly as collected | `laws`, `articles` |
| Clean | Normalized Arabic text | `articles_normalized` |
| Gold | Metrics ready for the dashboard | `metrics_structure`, `metrics_text`, `metrics_terms`, `dashboard/data/metrics.csv` |

Pipeline (Airflow DAG `qanun_pulse_pipeline`):
`ingest → split_articles → metrics_structure / metrics_text / metrics_terms → export_dashboard_data`

Design choice: the dashboard reads `metrics.csv`, not the database. So it keeps working when the database is stopped, and it holds no database credentials. The database is used only by the pipeline.

## Data Sources

- **[Manshurat Qanuniya](https://manshurat.org)**: open-access Arabic legal database run by the Law and Society Research Unit at the American University in Cairo.

## Metrics

| # | Metric | What it answers |
|---|---|---|
| 1 | Structure tracker | How many articles and chapters does each version have, and how long is the average article? |
| 2 | Legislative instability index | Which laws are amended most often and by how much text? |
| 3 | Sentence length and density | Is legal language getting denser over time? |
| 4 | New terminology log | Which legal terms appear for the first time in each amendment? |
| 5 | Cross-domain comparison | How does the language of the Constitution compare with the Labor Law and the Penal Code at the same point in time? |

## Requirements

- Docker with Docker Compose v2.20 or newer
- Git
- Python 3.13 and uv (only for running the tests)

```bash
git clone https://github.com/Youssefay-cloud/Qanon-Pulse.git
cd Qanon-Pulse
```

## Settings files

Settings live in env files in the repo root. The real one contains passwords and is **not** committed (see `.gitignore`).

| File | Purpose | In Git |
|---|---|---|
| `.env.example` | Template with placeholders | Yes |
| `.env` | Local settings and secrets | No |

`.env.example`:

```env
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@HOST:5432/qanon_db
POSTGRES_USER=xxx
POSTGRES_PASSWORD=xxx
```

Create your local settings file and fill in the values:

```bash
cp .env.example .env
```

## Run local

1. In `.env`, set a local user and password, and make `DATABASE_URL` point to the `db` container:

   ```env
   DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@db:5432/qanon_db
   POSTGRES_USER=USER
   POSTGRES_PASSWORD=PASSWORD
   ```

2. Start the stack:

   ```bash
   docker compose up -d --build
   ```

3. Open Airflow at <http://localhost:8081> and trigger `qanun_pulse_pipeline`. Wait until every task is green.
4. Open the dashboard at <http://localhost:8501>. pgAdmin is at <http://localhost:5050>.

Run the tests:

```bash
uv run pytest
```

## Project Status

| Stage | Status |
|---|---|
| Ingestion (JSON to PostgreSQL) | Done |
| Arabic normalization (`articles_normalized`) | Done |
| Article splitter | Done |
| Metrics computation | Done |
| Airflow orchestration | Done |
| Dashboard (Streamlit) | Done |
| Local deployment (Docker Compose) | Done |