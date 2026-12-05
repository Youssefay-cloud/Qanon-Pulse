# Qanun Pulse

Qanun Pulse is a local data warehouse for Egyptian legislation. Given a sample
of the [Manshurat Qanuniya](https://manshurat.org) archive, it can answer:

- **Which version of a law was in force on a given date?**
- **Which documents do we know about — and which ones do we actually have text for?**
- **Which documents amend or regulate which others?**

It runs entirely on one machine with Docker Compose: PostgreSQL, Airflow, dbt
and Streamlit. No cloud services, no API keys.

This is a graduation project, so the scope is deliberately narrow: it does a few
things properly and says plainly what it does not do.

> **At a glance:** 32 documents (24 with text) · 396 articles · 9 version
> windows · 16 document relations · 32 pytest tests + 35 dbt tests.

## Requirements

- Docker Desktop with Compose v2
- Git
- Python 3.13 and [uv](https://docs.astral.sh/uv/) — only for running the Python
  tests on your machine

Python dependencies are pinned in `uv.lock` and installed by the container
images. There is nothing to `pip install` by hand.

## Architecture 

![arch](docs/architecutre.png)

## Quick start

**1. Configure.** Copy the example file and choose one username and password:

```bash
cp .env.example .env
```

```env
DATABASE_URL=postgresql+psycopg2://root:yourpassword@db:5432/qanon_db
POSTGRES_USER=root
POSTGRES_PASSWORD=yourpassword
```

Use the same credentials on all three lines. `db` is the Compose service name,
not `localhost`. The dbt connection is derived from these values in
`docker-compose.yaml`; you do not set it separately.

**2. Start the stack.**

```bash
docker compose up -d --build
```

The first build takes a few minutes. `docker compose ps` should show `db`,
`pgadmin`, `dashboard` and `airflow` running.

**3. Run the pipeline.** Open <http://localhost:8081> and trigger the DAG
**`qanun_pulse_pipeline`**. Airflow runs in local development mode, so its login
accepts any username and password. Wait for all eight tasks to turn green: the
warehouse task runs `dbt build`, and a failed test stops the pipeline before
anything downstream runs.

**4. Open the dashboard.** <http://localhost:8501> has four tabs: Coverage,
Version timeline, Amendments, Text metrics.

**5. Check the numbers.**

```bash
docker compose exec -T db psql -U root -d qanon_db -c "
select (select count(*) from marts.dim_document)             as documents,
       (select count(*) from marts.dim_document_version)     as versions,
       (select count(*) from marts.fct_article)              as articles,
       (select count(*) from marts.bridge_document_relation) as relations;"
```

```
 documents | versions | articles | relations
-----------+----------+----------+-----------
        32 |        9 |      396 |        16
```

If you changed `POSTGRES_USER` in `.env`, use that name instead of `root`.

## Using the warehouse

The project exists to answer questions like this one:

```sql
-- What version of the Competition Law was in force on 2016-01-01?
select version_doc_id, valid_from, valid_to
from intermediate.int_law_version
where base_doc_id = 'law_3_2005'
  and date_status = 'known'
  and valid_from <= date '2016-01-01'
  and valid_to   >  date '2016-01-01';
-- law_56_2014 | 2014-07-03 | 2019-04-09
```

The dashboard exposes the same answers. For direct SQL, pgAdmin is at
<http://localhost:5050>.

### How it fits together

```
Airflow   ingest → ingest_seed → split_articles → build_warehouse
          → metrics_* → export_dashboard_data

dbt       raw → staging → intermediate → marts

Serve     marts → CSV → Streamlit
```

| Mart | Rows | Grain |
|---|---|---|
| `marts.dim_document` | 32 | one document |
| `marts.dim_document_version` | 9 | one effective-dated version |
| `marts.fct_article` | 396 | one article |
| `marts.bridge_document_relation` | 16 | one typed edge |

The dashboard reads CSV exports of the marts, so it holds no database
credentials and still renders the last export when the database is stopped.

### Run the tests

```bash
uv run pytest
```

This runs 32 contract tests for the seed files and Arabic text processing. The
warehouse adds 35 dbt tests — 29 column contracts and 6 business invariants:

```bash
docker compose exec -T airflow /home/airflow/pipeline-venv/bin/dbt build \
  --project-dir /home/airflow/project/dbt \
  --profiles-dir /home/airflow/project/dbt
```

`PASS=45` means 10 models built and 35 tests passed. See `docs/TESTING.md` for
what each invariant protects.

### Stop or reset

```bash
docker compose down       # stop, keep the database
docker compose down -v    # stop and delete all data
```

## Project layout

```
ingestion/   JSON and seed loaders
dbt/         staging, intermediate and mart models, plus tests
transform/   Arabic normalization, article splitting, metrics, CSV export
airflow/     the eight-task DAG
dashboard/   Streamlit app
data/seed/   citizen-law seed and amendment chain
tests/       pytest contract tests
docs/        design documentation and testing guide
```

## Data and provenance

The source is **[Manshurat Qanuniya](https://manshurat.org)**, an open-access
Arabic legal database maintained by the Law and Society Research Unit at the
American University in Cairo.

Document metadata, relations and effective dates are transcribed into
`data/seed/amendment_chains.json`, with a source note on every row. Original
PDFs are not redistributed; the repository publishes derived metrics and short
quotations only. Section 8 of `docs/PROJECT_DOCUMENTATION.md` records where each
fact came from.

## Limitations

Qanun Pulse is intentionally narrow:

- **No OCR.** Eight of the nine version-chain documents have no usable text —
  they are scans, or their text layer is reversed or otherwise unreadable. They
  appear in the warehouse as documents with zero articles: a finding, not a
  silent gap.
- **No amendment diffing.** The chain knows *who* amended *what* and *when*; for
  most of those laws the amended text is not available in machine-readable form.
- **Not the full corpus.** 24 documents with text, not all Egyptian legislation.
- **Three documents lack a verified title** and are flagged
  `title_source = 'missing'`.
- **Not legal advice.**

## Further reading

- `docs/PROJECT_DOCUMENTATION.md` — the problem, data sources, data model, SCD2
  timeline and pipeline design.
- `docs/TESTING.md` — the three test layers, the six invariants, and what each
  failure means.
