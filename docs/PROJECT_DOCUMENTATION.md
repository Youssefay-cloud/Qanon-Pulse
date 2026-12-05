# Qanun Pulse

### A legal-document data warehouse for Egyptian legislation

| | |
|---|---|
| **Project type** | Graduation project — Data Engineering / Data Warehousing |
| **Domain** | Egyptian legislation (Arabic) |
| **Primary source** | [manshurat.org](https://manshurat.org) — open-access Arabic legal database |
| **Stack** | PostgreSQL · dbt · Apache Airflow · Streamlit · Docker |
| **Document version** | 1.1 |
| **Last updated** | 5 December 2026 |

---

## Table of contents

1. [Executive summary](#1-executive-summary)
2. [The problem](#2-the-problem)
3. [The idea](#3-the-idea)
4. [Goals and non-goals](#4-goals-and-non-goals)
5. [Who uses it](#5-who-uses-it)
6. [What the project does, end to end](#6-what-the-project-does-end-to-end)
7. [Architecture](#7-architecture)
8. [Data sources](#8-data-sources)
9. [Data model](#9-data-model)
10. [Pipeline stages](#10-pipeline-stages)
11. [Arabic text processing](#11-arabic-text-processing)
12. [Amendment reconstruction](#12-amendment-reconstruction)
13. [Metrics catalog](#13-metrics-catalog)
14. [Technology stack](#14-technology-stack)
15. [Repository layout](#15-repository-layout)
16. [Running the project](#16-running-the-project)
17. [Dashboard specification](#17-dashboard-specification)
18. [Testing and data quality](#18-testing-and-data-quality)
19. [Orchestration](#19-orchestration)
20. [Deployment](#20-deployment)
21. [Limitations and risks](#21-limitations-and-risks)
22. [Roadmap](#22-roadmap)
23. [Glossary](#23-glossary)
24. [Defense notes](#24-defense-notes)
25. [References](#25-references)

---

## 1. Executive summary

**Qanun Pulse is a data warehouse for Egyptian legal documents.**

It starts from a curated sample of the open-access archive *Manshurat Qanuniya*,
normalises the Arabic text that PDF extraction damages, splits each document into
articles, and gives the result a structure the source does not have: **documents,
dated versions, and typed relations between them**.

The warehouse answers three questions:

> *Which version of the Competition Law was in force on 1 January 2016?*
> *Which documents do we actually have text for?*
> *Who amended Law 3/2005, and which regulation implements it?*

The answers come from four dbt marts, 67 automated checks, an Airflow pipeline
and a four-tab dashboard. The project deliberately stops where the data stops:
eight of the nine chain documents have no usable text, and the warehouse reports
them as missing instead of inventing content.

**In one sentence:** Qanun Pulse turns a pile of Arabic legal documents into a
queryable, versioned, honest warehouse — and tells you what it does not know.

---

## 2. The problem

### 2.1 The legal corpus is fragmented by design

Egyptian legislation is published the way it has been published for a century: a law is issued, then later amended by *other* laws, each published separately in the Official Gazette (*الجريدة الرسمية*). The base law is **never re-printed** in consolidated form.

So the "current" text of any article is not stored anywhere. It is the result of applying a chain of operations:

```
Law 3/2005  ──190/2008──▶  ──193/2008──▶  ──56/2014──▶  ──15/2019──▶  ──175/2022──▶  today
```

To know what an article says today, a lawyer must:

1. find the base law,
2. find every amendment,
3. work out which amendments are still in force (some are themselves repealed),
4. apply them in the right order,
5. and do this by hand.

This is slow, error-prone, and impossible to do at scale.

### 2.2 The data is hostile

Even if you only want the *text*, the source is difficult:

| Obstacle | Consequence |
|---|---|
| Documents are **scanned images** | No text to search, extract or analyse |
| Some PDFs have a **text layer**, but it is broken | Characters arrive in visual order (reversed) and in Arabic *presentation forms* |
| Documents are **heterogeneous** | Laws, regulations, presidential decisions, ministerial decisions and international treaties share no common schema |
| The archive contains **duplicates** | The same amendment appears under two different URLs |
| Text is **normalised inconsistently** | Persian `ی` instead of Arabic `ي`, Arabic-Indic digits `٢٠٢٥`, tatweel padding, line-break artefacts |
| Failures are **silent** | A document with no extractable text is simply dropped and disappears from the dashboard |

The last point is the most dangerous in a data project: **half of the current corpus is missing from the analytics and nothing warns you.**

### 2.3 The three questions the project must answer

Everything in the design serves these three questions:

| # | Question | Who asks it |
|---|---|---|
| **Q1** | What is in this corpus, and how trustworthy is each document? | Researcher, data engineer |
| **Q2** | How has this law changed over time, article by article? | Lawyer, journalist, student |
| **Q3** | Which laws are amended most, and how disruptive are those amendments? | Policy analyst, regulator |

A dashboard that cannot answer Q1 will produce wrong answers to Q2 and Q3. That is why data quality is a first-class part of the model, not an afterthought.

---

## 3. The idea

### 3.1 Core insight

> **Legal documents are not rows. They are nodes in a version graph.**

Most document-analytics projects treat each PDF as one record. That model cannot represent an amendment, because an amendment has no meaning on its own — it only means something *relative to a target article*.

Qanun Pulse therefore models three distinct things:

1. **Documents** — the physical thing published (a law, a decree, a regulation).
2. **Articles** — the atomic unit of legal text, the grain of the fact table.
3. **Relations** — typed edges between documents (`amends`, `amended_by`, `has_regulation`, `repeals`).

Once relations are explicit, versioning becomes a computation instead of a research task.

### 3.2 The name

*Qanun* (قانون) means "law". *Pulse* is the signal the warehouse measures: how fast a law changes, how much text each amendment moves, and where the corpus is unhealthy. The dashboard is a monitor for the legal corpus, not a search engine.

### 3.3 What makes it a data-warehouse project

A scraper would stop at "download PDFs and search them". This project goes further, and each step is a recognised warehouse concept:

| Warehouse concept | Where it appears |
|---|---|
| Layered architecture (raw → staging → core → marts) | Schema design |
| Star schema, fact and dimension tables | `fct_article`, `dim_document`, … |
| Grain declaration | "one row per article per document version" |
| Surrogate keys | `document_sk`, `article_sk` |
| Slowly changing dimensions (SCD2) | `dim_document_version` |
| Data quality tests | dbt `unique`, `not_null`, `relationships`, `accepted_values` |
| Idempotent, orchestrated loads | Airflow DAG + full-refresh dbt runs |
| Serving layer / semantic layer | `marts` schema + Streamlit |
| Lineage and documentation | `dbt docs` |

---

## 4. Goals and non-goals

### 4.1 Product goals

| Goal | Status |
|---|---|
| Make the corpus visible, including documents with no text | Done: 32 documents, 24 with text |
| Make the amendment chain queryable at document level | Done: 9 version windows, 16 relation rows |
| Reconstruct article-level amendment diffs | Not built: the amended texts are not machine-readable (§9.8) |
| Make quality measurable per document | Partial: `text_available` and `title_source`; no quality-score table |
| Make the three core questions answerable without SQL | Done: four-tab dashboard |

### 4.2 Engineering goals

1. Reproducible from a clean clone with a small number of commands.
2. Every transformation tested; every table documented.
3. Raw data never overwritten — every derived value is traceable to its source.
4. The pipeline is idempotent: running it twice produces the same warehouse.
5. The serving layer reads from tested marts, never from raw tables.

### 4.3 Learning goals

The project is also a demonstration that the author can:

- design a star schema and defend the grain,
- implement SCD2 and explain why it is needed,
- write tested dbt models and read the lineage graph,
- handle Arabic/RTL text as a data-engineering problem,
- orchestrate a multi-step pipeline and document its failure modes.

### 4.4 Non-goals (explicitly out of scope)

These are **not failures**; they are scope decisions that will be listed as future work:

| Not doing | Why |
|---|---|
| Legal advice or authoritative text | The warehouse is analytical, not a legal reference service |
| OCR, including the eight scanned chain documents | Out of scope for this phase; they are reported as missing, never guessed |
| Automatic extraction of amendment operations for every document | Accuracy too low; a verified seed is used instead (see §12.2) |
| Dashboard authentication / multi-tenant users | Single-user academic deployment |
| Real-time ingestion | The corpus changes slowly; a batch schedule is correct |
| Translation to English | Out of scope; the domain is Arabic |

---

## 5. Who uses it

### 5.1 Personas

| Persona | Need | What they use |
|---|---|---|
| **Law student** | "Which version was in force on this date?" | Version timeline |
| **Lawyer / legal researcher** | "Which amendments touched this law, and when?" | Amendments tab, version windows |
| **Journalist** | "What does the archive actually contain?" | Coverage tab |
| **Policy analyst** | "How do documents differ in length and density?" | Text metrics tab |
| **Data engineer / examiner** | "Is this pipeline trustworthy?" | dbt tests, `docs/TESTING.md`, lineage |

### 5.2 User stories (acceptance criteria)

- *As a visitor*, I can see how many documents the warehouse holds, **including the ones with no text**.
- *As a researcher*, I can select a law chain and see its versions in effective-date order.
- *As a lawyer*, I can ask which version was in force on a date and get either the answer or an explicit "cannot determine".
- *As an analyst*, I can compare documents on article count, sentence length, long-word ratio and term density.
- *As an examiner*, I can see the 35 dbt tests and 32 pytest tests and know what each failure means.
- *As a maintainer*, I can rebuild the warehouse with one compose command and one DAG run.

---

## 6. What the project does, end to end

§6.1–6.2 describe the full target pipeline that motivated the design. The built
pipeline starts from pre-extracted text and a hand-verified seed; §10 lists the
eight tasks that actually run.

### 6.1 The journey of one document

Take **Law 3/2005 (Competition Law)**:

```
manshurat.org/node/360
        │
        ├── metadata page  → number=3, year=2005, issued=2005-02-15,
        │                    effective=2005-05-16, status=معدل (amended)
        ├── relations page → "amended by" 190/2008, 193/2008, 56/2014,
        │                    15/2019, 175/2022 ; "has regulation" 1316/2005
        └── file download  → PDF, 10 pages, scanned images, no text layer
                │
                ▼
        OCR  ──▶ Arabic text (with errors, confidence per page)
                │
                ▼
        repair ──▶ presentation forms → real letters, visual order → logical order
                │
                ▼
        segment ──▶ 41 articles, each with a number and a body
                │
                ▼
        quality ──▶ arabic_ratio=0.94, header_count=41, ocr_confidence=0.81
                │
                ▼
        warehouse ──▶ dim_document, fct_article
                │
                ▼
        versioning ──▶ apply 175/2022's operations
                │
                ▼
        dashboard ──▶ "Article 11(2) changed on 2022-12-30"
```

### 6.2 The journey of one amendment

Take **Law 175/2022**, which amended the Competition Law to regulate *economic concentration* (التركز الاقتصادي):

1. Its text is extracted (this one has a text layer — but reversed).
2. The parser recognises the amendment formula:
   > «يستبدل بنص المواد (11/2)، (18)، (20/1) من قانون حماية المنافسة… النصوص الآتية:»
3. It proposes operations:

   | operation | target | payload |
   |---|---|---|
   | `replace` | article 11, item 2 | new text |
   | `replace` | article 18 | new text |
   | `replace` | article 20, paragraph 1 | new text |
   | `add` | article 19 (مكرر) | new text |

4. A human verifies the proposal against the source page and writes it into the seed file.
5. The seed is loaded by dbt and applied cumulatively to the base text.
6. A diff is computed between version *n−1* and version *n*.

The result is a defensible claim: **"this is what changed, here is the evidence, here is the confidence."**

This parser, the operation seed and the article diff are not built. The chain
seed records the documents, dates and relations; §9.8 lists what would unblock
the rest.

---

## 7. Architecture

### 7.1 Design principles

1. **Immutable raw layer.** Whatever arrives from the source is stored unchanged. Every later layer can be rebuilt.
2. **One grain per table.** Each fact table declares its grain in one sentence, and nothing violates it.
3. **Normalise late, normalise once.** Text is cleaned in one place (`staging`), not scattered across scripts.
4. **Flag, do not drop.** A document without usable text stays in the warehouse with `text_available = false` and is counted in coverage.
5. **Tested marts only.** The dashboard reads from `marts`, never from `raw`.
6. **Everything is code.** Schemas, seeds, tests and orchestration live in the repository.

### 7.2 Layered architecture

The layers below are the original design target. §7.4 maps them to what is
actually built, and §9 describes the tables that exist.

```
┌──────────────────────────────────────────────────────────────────────┐
│ 1. SOURCES — manshurat.org                                           │
│    • document pages   → metadata (number, year, dates, status, tags) │
│    • relations pages  → typed edges (amended by / has regulation)    │
│    • file downloads   → PDF (text layer or scanned image)            │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  acquire
┌───────────────────────────────▼──────────────────────────────────────┐
│ 2. RAW  (schema: raw) — immutable, exactly as received               │
│    raw.documents · raw.document_files · raw.document_relations       │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  extract  (text layer | OCR)
┌───────────────────────────────▼──────────────────────────────────────┐
│ 3. STAGING (schema: staging) — cleaned, typed, one row per article   │
│    stg_documents · stg_articles · stg_quality_checks                 │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  dbt
┌───────────────────────────────▼──────────────────────────────────────┐
│ 4. CORE (schema: core) — star schema                                 │
│    dim_document · dim_document_type · dim_source · dim_date          │
│    fct_article · bridge_document_relation                            │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  dbt
┌───────────────────────────────▼──────────────────────────────────────┐
│ 5. VERSIONING (schema: core / int)                                   │
│    seed_amendment_operation · int_law_version                        │
│    int_consolidated_article · int_article_diff                       │
│    fct_amendment_impact                                              │
└───────────────────────────────┬──────────────────────────────────────┘
                                │  dbt
┌───────────────────────────────▼──────────────────────────────────────┐
│ 6. MARTS (schema: marts)                                             │
│    mart_corpus_overview · mart_amendment_impact · mart_data_quality  │
│    mart_document_timeline                                            │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
┌───────────────────────────────▼──────────────────────────────────────┐
│ 7. SERVING                                                           │
│    Streamlit (4 pages) · read-only DB role · CSV snapshot            │
└──────────────────────────────────────────────────────────────────────┘
```

### 7.3 Layer responsibilities

| Layer | Question it answers | Mutability | Built by |
|---|---|---|---|
| `raw` | What exactly did the source say? | Append-only | Python (Airflow) |
| `staging` | What is the clean, typed version of it? | Rebuildable | Python + dbt |
| `core` | What are the entities and their relationships? | Rebuildable | dbt |
| `int` | What happened between versions? | Rebuildable | dbt |
| `marts` | What do we want to show? | Rebuildable | dbt |
| Serving | How is it presented? | Stateless | Streamlit |

### 7.4 From the original design to what is built

The full design was the plan. The repository implements a deliberately smaller
subset, and this table is the honest map.

| Capability | Original design | As built |
|---|---|---|
| Ingestion | `raw.*` with file metadata | `ingest` loads `laws`/`articles`; `ingest_seed` loads the five `raw_*` tables |
| Arabic repair | a staging model | `transform/arabic_text.py`, applied during article splitting; seed text is curated |
| Article splitting | `stg_articles` | `articles_normalized` + `stg_articles_unified` |
| Metrics | dbt metrics in marts | three pandas modules reading `marts.fct_article` |
| Orchestration | DAG + `dbt build` | 8-task DAG; `build_warehouse` runs `dbt build` |
| Data quality | `stg_quality_checks` + dbt tests | 35 dbt tests + 32 pytest contract tests; `text_available` flag |
| Versioning | SCD2 + amendment operations | SCD2 timeline for two chains; operations not built |
| Amendment graph | `bridge_document_relation` | same, 16 rows (8 stored + 8 derived) |
| Serving | four pages reading marts | four-tab Streamlit reading CSV exports |
| Tests | dbt + pytest | 32 pytest + 35 dbt |
| Deployment | local Compose + dbt in the image | same |

### 7.5 Component diagram (as built)

```mermaid
flowchart LR
    J[reshaped_laws.json] --> ING[ingest]
    SD[data/seed] --> SEED[ingest_seed]
    ING --> RAW[(laws · articles)]
    SEED --> RAWS[(raw_seed_records · raw_law_catalog<br/>raw_sources · raw_document_versions<br/>raw_document_relations)]
    RAW --> SPLIT[split_articles]
    SPLIT --> NORM[(articles_normalized)]
    RAW --> DBT[dbt build]
    RAWS --> DBT
    NORM --> DBT
    DBT --> M[(staging → intermediate<br/>4 marts)]
    M --> EXP[metrics + export]
    EXP --> CSV[(dashboard/data/*.csv)]
    CSV --> UI[Streamlit]
    AF[Airflow DAG] -.orchestrates.-> ING
    AF -.orchestrates.-> SEED
    AF -.orchestrates.-> SPLIT
    AF -.orchestrates.-> DBT
    AF -.orchestrates.-> EXP
```

### 7.6 Why these choices

| Choice | Alternative | Why this one |
|---|---|---|
| PostgreSQL | MongoDB | The problem is relational (versions, joins, referential integrity) |
| dbt | Hand-written pandas | Tests, lineage, docs and SQL models in one tool |
| Star schema | One wide table | Amendments and article-level grain need joins, not columns |
| Airflow | Cron + shell | Visible dependencies, retries, failure handling |
| Streamlit | React app | Fastest path to a data app; already in the stack |
| CSV snapshot for serving | Live DB connection | Dashboard survives database shutdown and holds no credentials |

---

## 8. Data sources

### 8.1 Anatomy of manshurat.org

The archive is a Drupal site with three useful surfaces per document:

| Surface | URL pattern | What it gives |
|---|---|---|
| **Document page** | `/node/{id}` or `/content/{slug}` | Metadata: type, number, year, issuer, issue date, effective date, status, tags, sector |
| **Relations page** | `/node/{id}/relations` | **Typed edges**, written in plain Arabic |
| **File** | `/file/{id}/download?token=…` | The PDF |

The relations page is the most valuable discovery of the inventory. It states relationships explicitly:

> «تم تعديله بواسطة …» — *amended by …*
> «له لائحة تنفيذية …» — *has an executive regulation …*

This is **ground truth for the amendment graph**, and it validates the project's hybrid strategy: the archive tells us *which* documents are connected; the document text tells us *what* changed.

### 8.2 Metadata fields available

Every document page exposes a consistent metadata block:

| Field (Arabic) | Field (English) | Example |
|---|---|---|
| نوع الوثيقة | document type | قانون / لائحة / قرار رئاسي / قرار وزاري / اتفاقية دولية |
| رقم الوثيقة | number | 3 |
| سنة الإصدار | year | 2005 |
| تاريخ إصدار الوثيقة | issue date | 15 فبراير 2005 |
| تاريخ النشر | publication date | 15 فبراير 2005 |
| تاريخ العمل به | effective date | 16 مايو 2005 |
| الحالة | status | ساري / معدل / ملغى |
| اسم المصدر / صفة المصدر | issuer | رئيس الجمهورية |
| القطاع | sector | التجارة والاستثمار والصناعة |

The **effective date** (`تاريخ العمل به`) is what makes SCD2 possible: it defines when a version becomes true.

### 8.3 Corpus inventory

**The ten documents loaded by the JSON pipeline (5 with text):**

| # | Document | Type | No./Year | Pages | Text source | In analytics |
|---|---|---|---|---|---|---|
| 1 | قانون الإجراءات الجنائية | Law | 174/2025 | 137 | scanned, no text | no |
| 2 | قانون العمل الجديد | Law | 14/2025 | 110 | broken text layer | yes |
| 3 | تشكيل الحكومة الجديدة | Presidential decree | 258/2024 | 5 | reversed text layer | no — hardcoded exclusion (§18.4) |
| 4 | تفويض رئيس الوزراء | Presidential decree | 304/2024 | 4 | broken text layer | yes |
| 5 | تعديل اللائحة التنفيذية لقانون حماية المنافسة | Regulation amendment | 1120/2024 | 11 | broken text layer | yes |
| 6 | اللائحة التنفيذية لقانون إلغاء الإعفاءات الضريبية | Regulation | 242/2024 | 4 | OCR layer | yes |
| 7 | اتفاق المظلة مع شركاء التنمية | International agreement | 143/2017 | — | no text | no |
| 8 | الاتفاق الفرعي مع كندا | International agreement | 94/2017 | — | no text | no |
| 9 | تنظيم مراكز الإعلانات الهاتفية | Ministerial decision | 4746/2026 | — | no text | no |
| 10 | تحول شركة مصر للهيدروجين الأخضر | Ministerial decision | 25/2024 | 3 | broken text layer | yes |

> **Finding:** five of these ten are absent from analytics — four have no text,
> and 258/2024 is dropped by a hardcoded reversal workaround rather than flagged.
> The seed adds 14 more documents with text and the chain metadata, bringing the
> warehouse to 32 documents: 24 with text and 8 without. The eight appear in the
> coverage view with zero articles instead of disappearing; 258/2024 does not,
> which is exactly the defect §18.4 records.

**The amendment chain (9 documents):**

| Role | Document | No./Year | Issued | Effective | Pages | Text available |
|---|---|---|---|---|---|---|
| Base law | قانون حماية المنافسة ومنع الممارسات الاحتكارية | 3/2005 | 2005-02-15 | 2005-05-16 | 10 | no (scan) |
| Amendment | تعديل بعض الأحكام | 190/2008 | 2008-06-22 | 2008-06-23 | 3 | no (scan) |
| Amendment | تعديل بعض الأحكام | 193/2008 | 2008-06-22 | 2008-06-22 | 1 | no (scan) |
| Amendment | تعديل بعض الأحكام | 56/2014 | 2014-07-02 | 2014-07-03 | 7 | no (scan) |
| Amendment | تعديل قانوني شئون التموين والمنافسة | 15/2019 | 2019-04-08 | 2019-04-09 | 3 | no (scan) |
| Amendment | تنظيم التركز الاقتصادي | 175/2022 | 2022-12-29 | 2022-12-30 | 10 | reversed text layer |
| Base regulation | اللائحة التنفيذية لقانون حماية المنافسة | 1316/2005 | 2005-08-16 | 2005-08-18 | 18 | no (scan) |
| Regulation amendment | تعديل بعض الأحكام | 2957/2010 | 2010-11-13 | 2010-11-14 | 2 | no (scan) |
| Regulation amendment | تعديل لتنظيم التركز الاقتصادي | 1120/2024 | — | — | 11 | **already in corpus** |

This gives **two chains**: six versions of the law, and three versions of its executive regulation. It is enough for a serious SCD2 demonstration without needing the whole archive.

**Also discovered:**

- **Duplicate:** 190/2008 exists twice (`/node/361` and `/node/29320`, both 43.06 KB). A deduplication rule is required, and it is a good example of a real warehouse concern.
- **Possible typo in the archive:** «إضافة مادة جديدة لقانون حماية المنافسة رقم 5 لسنة 2005» — the law number should be 3. A data-quality case worth documenting.

### 8.4 Source characteristics that shape the design

| Characteristic | Measured | Design consequence |
|---|---|---|
| Scanned PDFs | 7 of 9 chain documents have zero characters | OCR stage is mandatory for the chain |
| Reversed text layer | 175/2022, 14/2025, 1120/2024, 304/2024, 242/2024 | Line-level reversal + mirroring of brackets |
| Presentation forms | 68–72 % of characters in broken layers are U+FExx | NFKC normalisation before any matching |
| Persian letters | `ی` (U+06CC), `ک` (U+06A9) | Character mapping table |
| Arabic-Indic digits | `٢٠٢٥` | Digit mapping for parsing and sorting |
| Missing pages | Some documents have no text at all | Quality flag, never silent drop |
| Duplicate nodes | 190/2008 × 2 | Deduplication key + review |

### 8.5 Acquisition rules

1. **One request per document**, with a delay; the site is a small academic archive, not a scraping target.
2. **Store the source URL and file hash** so every row is traceable and duplicates are detectable.
3. **Never overwrite a downloaded file**; if the hash changes, record a new file version.
4. **Respect the archive:** attribute manshurat.org, do not redistribute the PDFs, and publish only derived metrics and short quotations.

---

## 9. Data model (as built)

### 9.1 Grain statements

| Table | Grain | Rows |
|---|---|---|
| `dim_document` | one row per document we can read or date | 32 |
| `dim_document_version` | one row per version window of a chain document | 9 |
| `fct_article` | one row per article | 396 |
| `bridge_document_relation` | one row per edge, stored or derived | 16 |
| `int_law_version` | one row per chain version, before hashing | 9 |

If a number cannot be attached to one of these grains, it belongs in a different table.

### 9.2 Schema

```mermaid
erDiagram
    dim_document ||--o{ fct_article : contains
    dim_document ||--o{ dim_document_version : "base document"
    dim_document_version ||--o{ fct_article : "version (nullable)"
    dim_document ||--o{ bridge_document_relation : source
    dim_document ||--o{ bridge_document_relation : target
```

`fct_article.version_sk` is nullable on purpose: only `1120/2024` (22 articles)
belongs to a document with a known version window. The other 374 articles
resolve to a document but not to a version.

### 9.3 Table catalog

#### Dimensions

| Table | Key | Main attributes |
|---|---|---|
| `dim_document` | `document_sk` | `document_key` (`number/year`), title, `title_source`, `doc_type`, `role`, issued/effective date, `pages`, `text_available`, `in_chain`, source URL |
| `dim_document_version` | `version_sk` | base document, version document, `version_no`, `date_status`, `end_status`, `valid_from`, `valid_to`, `is_current`, `is_amendment` |

`dim_document` is the union of the article corpus (24 documents) and the version
chain (9 documents); `1120/2024` is in both, hence 32 rows.

#### Fact

| Table | Grain | Measures |
|---|---|---|
| `fct_article` | article | `char_count`, `word_count`; text itself is carried as a degenerate dimension so the dashboard reads marts only |

#### Bridge and intermediate

| Table | Purpose |
|---|---|
| `bridge_document_relation` | typed edges: `amends`, `has_regulation` stored; `amended_by`, `regulates` generated |
| `int_law_version` | ordered chain versions with effective dates, before surrogate keys |

#### Staging

`stg_seed_articles`, `stg_articles_unified`, `stg_document_versions`,
`stg_document_relations`, `stg_law_catalog`.

### 9.4 Keys

Surrogate keys are a 60-bit slice of `md5` of the natural key, stored as
`bigint`, and never change once facts exist:

- `document_sk = md5(document_key)`, where `document_key = 'number/year'`
- `version_sk = md5(version_doc_id | version_no)`
- `relation_sk = md5(source > target : relation_type)`

The natural keys stay in the tables as tested columns. Every mart joins on
`document_key`, so there is one key system, not two.

### 9.5 SCD2 for document versions

Competition Law 3/2005, ordered by **effective date**, not document number:

| Version | Document | valid_from | valid_to | end_status | current |
|---|---|---|---|---|---|
| 1 | 3/2005 | 2005-05-16 | 2008-06-22 | known | no |
| 2 | 193/2008 | 2008-06-22 | 2008-06-23 | known | no |
| 3 | 190/2008 | 2008-06-23 | 2014-07-03 | known | no |
| 4 | 56/2014 | 2014-07-03 | 2019-04-09 | known | no |
| 5 | 15/2019 | 2019-04-09 | 2022-12-30 | known | no |
| 6 | 175/2022 | 2022-12-30 | 9999-12-31 | open | **yes** |

Regulation 1316/2005:

| Version | Document | valid_from | valid_to | end_status | current |
|---|---|---|---|---|---|
| 1 | 1316/2005 | 2005-08-18 | 2010-11-14 | known | no |
| 2 | 2957/2010 | 2010-11-14 | null | unknown | no |
| 3 | 1120/2024 | null | null | unknown | **yes** |

Rules, each enforced by a dbt test:

1. `valid_from` is the document's `effective_on`, copied, never computed.
2. `valid_to` is the next version's `valid_from`; `9999-12-31` only for a
   genuinely open version.
3. `end_status = 'unknown'` means a successor exists but its effective date is
   not in the archive. The window is left null and as-of queries must refuse it.
4. Exactly one version per chain has `is_current = true`.
5. 193/2008 (2008-06-22) precedes 190/2008 (2008-06-23) even though its number
   is lower — ordering by number would be wrong.

### 9.6 Amendment graph

Eight edges are stored, one direction only:

| source | target | relation_type | evidence |
|---|---|---|---|
| 190/2008 | 3/2005 | `amends` | relations page |
| 193/2008 | 3/2005 | `amends` | relations page |
| 56/2014 | 3/2005 | `amends` | relations page |
| 15/2019 | 3/2005 | `amends` | relations page |
| 175/2022 | 3/2005 | `amends` | relations page |
| 1316/2005 | 3/2005 | `has_regulation` | «له لائحة تنفيذية» |
| 2957/2010 | 1316/2005 | `amends` | relations page |
| 1120/2024 | 1316/2005 | `amends` | relations page |

dbt derives the inverses: 7 `amended_by` and 1 `regulates`, for 16 rows total.
Storing both directions would double the source of truth and drift.

### 9.7 Why not one wide table

A single table would need one column per amendment — unbounded, and wrong as soon
as a second chain appears. It would also force the article grain and the document
grain into the same row: document-level totals repeated on every article row and
double-counted in any aggregate.

### 9.8 Deliberately not built

| Item | Why not | What would unblock it |
|---|---|---|
| `dim_date` | facts have no event dates; time lives in the SCD2 windows | a fact with its own event date |
| `dim_document_type` | four values; a text column plus `accepted_values` suffices | a type hierarchy with attributes |
| `dim_source` | source is an attribute of a document or article | many-to-many source licensing |
| `fct_amendment_impact` | needs article-level amendment text; only `1120/2024` has text, and it amends a scanned regulation | OCR or a curated text subset |
| `int_article_diff`, `int_consolidated_article` | same dependency | same |
| OCR pipeline | data acquisition, not modelling; out of scope for this phase | Tesseract run over the 8 documents without usable text |
| Curated chain subset | additive; it fills article rows without touching the schema | one more seed file and one model |

### 9.9 Coverage

- 32 documents known: 24 with text, 8 chain documents without usable text.
- 396 articles: 342 from the extraction pipeline and 54 from the seed. The seed
  replaced 8 of the pipeline's 350 articles, so no key appears twice.
- 9 chain versions, 16 relation rows, 24 per-law metric rows.
- The 8 zero-article documents are the project's headline data-quality finding.

---

## 10. Pipeline (as built)

| # | Task | Input | Output | Gate |
|---|---|---|---|---|
| 1 | `ingest` | `data/reshaped_laws.json` | `laws`, `articles` | — |
| 2 | `ingest_seed` | `data/seed/` | `raw_seed_records`, `raw_law_catalog`, `raw_sources`, `raw_document_versions`, `raw_document_relations` | — |
| 3 | `split_articles` | `articles` | `articles_normalized` | — |
| 4 | `build_warehouse` | raw and staging tables | staging → intermediate → marts | 35 dbt tests |
| 5 | `metrics_structure` | `marts.fct_article` | `metrics_structure` | — |
| 6 | `metrics_text` | `marts.fct_article` | `metrics_text` | — |
| 7 | `metrics_terms` | `marts.fct_article` | `metrics_terms` | — |
| 8 | `export_dashboard_data` | metrics + marts | 4 CSVs | — |

Airflow orders the systems; dbt orders the models. `build_warehouse` runs
`dbt build`, so a broken timeline stops the pipeline before any metric or export
is produced. The 32 pytest contract tests run on the host (`uv run pytest`) and
are not part of the DAG.

### 10.1 dbt layers

- **staging** — typed, renamed, one model per source concern.
- **intermediate** — `int_law_version`, the SCD2 engine.
- **marts** — the four tables the dashboard and the analyst use.

### 10.2 Deferred stages

Text extraction/OCR, quality assessment tables, amendment diffing and impact
scoring were designed in earlier drafts and are not built. They depend on text
that the archive does not provide in machine-readable form; §9.8 records the
dependency. The modelling boundary is deliberate: the warehouse is complete for
what the data supports, and explicit about what it does not.

---

## 11. Arabic text processing

This is where most of the project's technical difficulty lives, and it is a legitimate data-engineering topic: **encoding and text order are data-quality dimensions**, exactly like nullability or referential integrity.

### 11.1 The five defects

| # | Defect | Symptom | Example |
|---|---|---|---|
| 1 | **Visual order** | Lines are stored right-to-left as displayed | `ﺔﻧﺳ رﺑﻣﺳﯾد` instead of `ديسمبر سنة` |
| 2 | **Presentation forms** | Glyphs from U+FB50–U+FEFF instead of base letters | `ﺍﻟﻤﺎﺩﺓ` instead of `المادة` |
| 3 | **Mirrored punctuation** | Brackets appear flipped after reversal | `)` becomes `(` |
| 4 | **LTR runs reversed** | Numbers and Latin inside RTL lines | `5002` instead of `2005` |
| 5 | **Orthographic variants** | Persian yeh/kaf, Arabic-Indic digits, tatweel | `ی`, `ک`, `٢٠٢٥`, `ــــ` |

### 11.2 Normalisation rules

| Rule | Operation | Applied at |
|---|---|---|
| Reverse line | `line[::-1]` | staging (only if reversal detected) |
| Mirror brackets | `()[]{}<>«»` ↔ `)(][}{><»«` | staging |
| Un-reverse LTR runs | reverse digit/Latin sequences back | staging |
| Presentation forms | `unicodedata.normalize("NFKC", …)` | staging |
| Tatweel | remove U+0640 | staging |
| Diacritics | remove U+064B–U+0652, U+0670 | staging |
| Persian letters | `ی→ي`, `ک→ك` | staging |
| Digits | `٠-٩` and `۰-۹` → `0-9` | staging |
| Whitespace | collapse runs, preserve paragraph breaks | staging |
| Hamza (search only) | `أ إ آ → ا` | a **separate** search column |

**Critical rule:** the display text and the search text are different columns. Aggressive normalisation (dropping hamza, collapsing spaces) must never destroy the display text. The current code normalises in place, which is why article text loses its paragraph structure — a defect to fix, not to copy.

### 11.3 Reversal detection

Not every document is reversed. The pipeline decides per document:

```
score = count("المادة" in text)            → 0 if reversed
      + count("ة" at line start)           → high if reversed
      + ratio of presentation forms        → high if reversed
```

If reversing the text increases the count of known Arabic legal markers (`المادة`, `قانون`, `مادة`), the document is marked `reversed = true`. The original design stored that decision in `stg_quality_checks`; that model is not built, so documents without usable text are flagged `text_available = false` in the seed instead.

### 11.4 Article segmentation

The splitter must handle Egyptian drafting conventions:

| Pattern | Example |
|---|---|
| Parenthesised ordinal | `( المادة الأولى )` |
| Numeric | `مادة ١` / `مادة 1` |
| Repeated article | `مادة 19 مكرر` |
| Item / paragraph | `(أ)`, `(1)`, `1-` |
| Cross-reference (must **not** split) | `المادة 143 من هذا القانون` |

Rules:

1. A header must start a line (after whitespace).
2. A match followed by `من` is a cross-reference, not a header.
3. Ordinal words are mapped to numbers (`الأولى → 1`, `الثانية → 2`, …).
4. `مكرر` is stored as a separate attribute, not glued to the number.
5. Text before the first header is kept as a `preamble` pseudo-article.

### 11.5 OCR

Measured on the base Competition Law with Tesseract 5.4 (`ara`, 300 dpi):

| Metric | Result |
|---|---|
| Readability | Good — sentences are understandable |
| Character accuracy | Roughly 85–90 % |
| **Article headers** | **Unreliable** — `المادة` is frequently read as `المسادة` |
| Digits | Unreliable — `3 لسنة 2005` read as `7 اسنة 7٠١0` |

**Conclusion:** naive OCR is enough to *read* a law but not enough to *split* it reliably, because the header is exactly the token that gets corrupted. Mitigations, in order of preference:

1. **Preprocess** — 400–600 dpi, grayscale, autocontrast, binarisation, deskew.
2. **Better traineddata** — `tessdata_best` for Arabic instead of `tessdata_fast`.
3. **Targeted post-correction** — a small, auditable confusion table for header tokens only (`المسادة → المادة`), never for body text.
4. **Human verification** — acceptable here because the operation list is small (~20 operations), not thousands of pages.

The honest position for the report: *OCR is a probabilistic stage; the warehouse records confidence and never pretends extraction is perfect.*

---

## 12. Amendment reconstruction

### 12.1 Operation types

Egyptian amendments use a small, stable vocabulary:

| Arabic | Type | Meaning |
|---|---|---|
| يستبدل | `replace` | Replace the text of an article, item or paragraph |
| يضاف | `add` | Insert a new article (often `مكرر`) |
| يلغى | `repeal` | Delete an article or a phrase |
| يستبدل … بكلمة | `replace_phrase` | Word-level substitution |
| يعاد ترقيم | `renumber` | Renumbering after insertion |

Each operation is stored with: source document, target document, target article, target part (item/paragraph), operation type, payload text, effective date, source page, confidence.

### 12.2 The hybrid approach

```
amendment text ──▶ parser proposes operations ──▶ human verifies ──▶ seed CSV ──▶ dbt
                        (recall)                    (precision)
```

- The **parser** maximises recall: it finds every `يستبدل`, `يضاف`, `يلغى` and the article references around it.
- The **human** guarantees precision: each proposal is checked against the source page and marked `verified`.
- The **seed** is version-controlled, so the reconstruction is reproducible and auditable.

Why not fully automatic? Because a wrong operation silently corrupts every downstream version, and because the corpus is small enough that verification is cheap. This is the correct engineering trade-off, and it should be defended as such.

### 12.3 Cumulative application

```
version_1 = base text
version_n = apply(version_{n-1}, operations where effective_date = d_n)
```

Ordering is by **effective date**, not publication date. When two amendments share an effective date (190/2008 and 193/2008 are one day apart), the order is recorded explicitly in the seed and flagged for review.

### 12.4 Diff

For each article present in two consecutive versions:

| Output | Definition |
|---|---|
| `change_type` | `added`, `removed`, `modified`, `unchanged` |
| `similarity` | `similarity(before, after)` using `pg_trgm` |
| `chars_added` / `chars_removed` | length delta |
| `words_added` / `words_removed` | token delta |
| `confidence` | min(OCR confidence, verification status) |

`pg_trgm` is used instead of exact equality because OCR noise would otherwise mark every article as changed.

### 12.5 Impact score

A transparent, tunable score — deliberately simple so it can be explained in one sentence:

```
impact = 100 × (
    0.40 × (1 − similarity)                 -- how much text changed
  + 0.30 × articles_touched / total_articles -- how wide the change is
  + 0.20 × recency_weight                   -- newer amendments weigh more
  + 0.10 × cross_reference_density          -- how connected the article is
)
```

Every term is in `[0, 1]`, so the score is in `[0, 100]`. The weights live in one dbt variable, not scattered through SQL. The score is a **ranking aid**, not a legal judgement, and the dashboard says so.

---

## 13. Metrics catalog

### 13.1 Implemented today

| Metric | Definition | Answers |
|---|---|---|
| `total_articles` | count of articles per document | How granular is the text? |
| `total_words` | sum of article word counts | How large is the document? |
| `avg_words_per_article` | mean words per article | How long is a typical article? |
| `max_article_words` / `min_article_words` | extremes | Are there outliers? |
| `avg_sentence_length_words` | words ÷ sentences | Is the style dense? |
| `avg_word_length_chars` | mean token length | Morphological complexity |
| `long_word_ratio` | tokens ≥ 7 chars ÷ tokens | Terminology heaviness |
| `lexical_diversity` | unique ÷ total tokens | Vocabulary richness (length-sensitive) |
| `legal_term_matches` | matches from a controlled list | Term frequency |
| `term_density_per_1000_words` | matches ÷ words × 1000 | Jargon density |

### 13.2 Planned

| Metric | Definition | Answers |
|---|---|---|
| `amendment_count` | number of amendments per document | Legislative instability |
| `amendment_frequency` | amendments ÷ years in force | Pace of change |
| `changed_article_ratio` | changed articles ÷ total articles | Breadth of reform |
| `avg_similarity` | mean similarity across changed articles | Depth of reform |
| `impact_score` | §12.5 | Composite disruption |
| `extraction_confidence` | OCR + verification confidence | Trustworthiness |
| `corpus_coverage` | documents with usable text ÷ total | Health of the warehouse |

### 13.3 Metric rules

1. Every metric has a definition, a grain, and a documented limitation.
2. Metrics that depend on text length are never compared across very different document sizes without a caveat.
3. `lexical_diversity` is reported but **not** used for ranking (it falls mechanically as texts grow).
4. A metric computed on a document with `text_available = false` has no article
   rows in the first place; the document stays visible in coverage, never in
   text metrics.

---

## 14. Technology stack

| Layer | Tool | Version | Role | Why |
|---|---|---|---|---|
| Database | PostgreSQL | 18 | Warehouse | Relational, mature, free |
| Transform | dbt-core + dbt-postgres | 1.12.8 | SQL models, tests, docs | Industry standard, examinable |
| Orchestration | Apache Airflow | 3.2.2 (standalone) | DAG, retries | Already in the stack |
| Language | Python | 3.13 | Ingestion, parsing | Existing codebase |
| Dataframes | pandas | 3.x | Light transformation | Existing codebase |
| DB access | SQLAlchemy, psycopg2 | 2.x / 2.9 | Connections | Existing codebase |
| Dashboard | Streamlit + Plotly | 1.67 / 7.x | Serving | Fast, already used |
| Containers | Docker Compose | v2.20+ | Local stack | Reproducible |

PDF extraction and OCR are not in the stack. The warehouse starts from
pre-extracted text and a hand-verified seed; §9.8 explains why.

**Local posture:** the stack runs on one laptop. The dashboard serves a CSV snapshot, so it needs no database credentials and keeps working when the database is stopped.

---

## 15. Repository layout

```
Qanun Pulse/
├── data/
│   ├── reshaped_laws.json          # raw corpus (10 documents)
│   └── seed/                       # citizen-law seed + amendment chain
├── ingestion/
│   ├── ingest.py                   # JSON → laws, articles
│   ├── ingest_seed.py              # seed JSON/JSONL → raw_* tables
│   └── Dockerfile
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── models/
│   │   ├── staging/                # 5 stg_* models
│   │   ├── intermediate/           # int_law_version (SCD2)
│   │   └── marts/                  # 2 dims, 1 fact, 1 bridge
│   └── tests/                      # 6 singular invariant tests
├── transform/
│   ├── arabic_text.py              # character normalisation
│   ├── split_articles.py           # article segmentation
│   ├── metrics_structure.py        # structural metrics
│   ├── metrics_text.py             # readability metrics
│   ├── metrics_terms.py            # legal-term density
│   ├── export_dashboard_data.py    # marts + metrics → CSV
│   ├── io.py                       # DB helpers and corpus reader
│   └── METRICS.md                  # metric definitions
├── airflow/
│   └── dags/qanon_pipeline.py      # 8-task DAG
├── dashboard/
│   ├── app.py                      # Streamlit, four tabs
│   └── data/                       # generated CSV exports (gitignored)
├── tests/                          # 32 pytest contract tests
├── docs/
│   ├── PROJECT_DOCUMENTATION.md    # this file
│   ├── TESTING.md                  # test layers and invariants
│   └── DEV_LOG.md                  # historical development notes
├── docker-compose.yaml
├── pyproject.toml
├── uv.lock
├── .env.example
└── README.md
```

---

## 16. Running the project

### 16.1 Prerequisites

- Docker with Compose v2.20+
- Python 3.13 and `uv` (for tests and dbt)

### 16.2 Local, current pipeline

```bash
git clone https://github.com/Youssefay-cloud/Qanon-Pulse.git
cd Qanon-Pulse
cp .env.example .env        # then edit the values
docker compose up -d --build
```

| Service | URL |
|---|---|
| Airflow | http://localhost:8081 |
| Dashboard | http://localhost:8501 |
| pgAdmin | http://localhost:5050 |

Trigger `qanun_pulse_pipeline` and wait for green tasks.

### 16.3 dbt

dbt runs inside the Airflow container, where the connection variables are
already set:

```bash
docker compose exec -T airflow /home/airflow/pipeline-venv/bin/dbt build \
  --project-dir /home/airflow/project/dbt \
  --profiles-dir /home/airflow/project/dbt
```

Use `dbt test --select tag:invariant` for the six business invariants only, and
`dbt docs generate` if you want the lineage graph. Do not run the host `dbt.exe`:
it is a different major version and does not see the container's `DBT_*`
environment.

### 16.4 Tests

```bash
uv run pytest
```

### 16.5 Rebuilding from scratch

```bash
docker compose down -v            # drop volumes
docker compose up -d --build
# trigger DAG → dbt build → dashboard refresh
```

A clean rebuild must produce identical row counts and identical metric values. That is the reproducibility test.

---

## 17. Dashboard (as built)

Streamlit app at `dashboard/app.py`, reading four CSV exports of the marts. It
has no database connection, so it still renders the last export when the
database is stopped.

| Tab | Question | Data |
|---|---|---|
| Coverage | Which documents exist, and which have text? | `marts.dim_document` + article counts |
| Version timeline | What was in force on date X? | `marts.dim_document_version` |
| Amendments | Which documents amend or regulate which others? | `marts.bridge_document_relation` |
| Text metrics | How do documents differ in length, readability and term density? | `metrics_*` + document attributes |

### 17.1 Coverage

- Four KPI cards: 32 documents, 24 with text, 396 articles, 9 chain documents.
- Horizontal bar chart of articles per document, coloured by `in_chain`.
- Table with title source, `text_available` and article count.
- The eight zero-article documents are shown, not filtered out.

### 17.2 Version timeline

- Chain selector (3/2005 or 1316/2005).
- Window table with `date_status`, `end_status`, dates and `is_current`.
- An "as of" date input; the app returns the covering version or explains why it
  cannot: before the first known version, indeterminate (successor undated), or
  no covering version.
- Gantt chart of known windows; undated versions are omitted and open windows
  run to today.

### 17.3 Amendments

- Counts per relation type: 7 `amends`, 7 `amended_by`, 1 `has_regulation`,
  1 `regulates`.
- Table with source, target, `is_derived` and evidence.

### 17.4 Text metrics

- Metric selector: words per article, sentence length, long-word ratio,
  legal-term density, lexical diversity, article count.
- Bar chart per document, coloured by `doc_type`.

### 17.5 Design rules

1. Every number comes from a mart or an exported derivative; no ad-hoc SQL in
   the app.
2. Missing data is displayed as missing; the app never fills gaps.
3. As-of queries refuse to guess when a window is undated.
4. The dashboard holds no database credentials.

---

## 18. Testing and data quality

### 18.1 Test layers

| Layer | Tool | Examples |
|---|---|---|
| Source contract | pytest | seed counts and natural keys; character normalization; digit, ordinal and article-number mapping; article splitting |
| Model | dbt | `unique`, `not_null`, `relationships`, `accepted_values` |
| Business rule | dbt singular tests | copied dates; contiguous windows; one current version per chain; no dropped seed rows |
| Rehearsal | manual | a clean rebuild produces identical row counts |

The 32 pytest tests and 35 dbt tests are described in `docs/TESTING.md`.

### 18.2 Quality checks per document

The original design specified the checks below. Only `has_text` is represented
in the built warehouse, as `dim_document.text_available`; the rest remain future
work and are not claimed as implemented.

| Check | Definition | Threshold |
|---|---|---|
| `has_text` | extracted characters > 0 | must pass |
| `arabic_ratio` | Arabic chars ÷ non-space chars | warn < 0.60 |
| `presentation_form_ratio` | U+FExx ÷ chars | fail > 0.05 after repair |
| `reversal_resolved` | markers found after repair | must pass |
| `header_count` | detected article headers | warn if 0 for a law |
| `coverage_ratio` | extracted chars ÷ expected from page count | warn < 500 chars/page |
| `ocr_confidence` | mean word confidence | warn < 0.75 |
| `duplicate_of` | same hash or same natural key | must be resolved |

### 18.3 Quality status

The built warehouse uses a boolean, `text_available`, rather than the three
statuses below. The principle is the same: a document without text stays in the
warehouse and is counted.

| Status | Meaning | Downstream treatment |
|---|---|---|
| `good` | All checks pass | Included in metrics and diffs |
| `partial` | Usable but flagged | Included with a visible badge |
| `failed` | No usable text | Excluded from text metrics, **still visible** in the corpus overview |

The rule that matters: **failed documents are counted, not deleted.** Silent exclusion is the defect this project exists to fix.

### 18.4 Known defects to encode as tests

1. Law 258/2024 is currently excluded by hard-coded `law_number == 258` in `split_articles.py`. That must become a data-driven quality flag.
2. `normalize()` collapses newlines, destroying paragraph structure — a regression test should assert paragraph preservation.
3. `normalize()` maps `أ/إ/آ → ا` in the display text — a test should assert the display text keeps hamza.
4. Half the corpus has no text — a test should assert `corpus_coverage` is reported, not assumed.

---

## 19. Orchestration

### 19.1 Current DAG

```
ingest → split_articles → [metrics_structure, metrics_text, metrics_terms] → export_dashboard_data
```

### 19.2 Target DAG

```
acquire → extract → repair → segment → assess
        → dbt build (staging → core → int → marts)
        → export snapshot
        → notify
```

### 19.3 Requirements

- Idempotent tasks (safe to re-run).
- Retries with backoff on network tasks only.
- A failure callback that records the failing document, not just the task.
- `dbt build` as one task so tests gate publication.
- A `max_active_runs = 1` constraint to avoid concurrent warehouse writes.

---

## 20. Deployment

### 20.1 Local edition

Docker Compose: Postgres, pgAdmin, Airflow, dashboard. The `manual` profile keeps one-off ingestion and transform services out of the default run.

The database is local, and the dashboard reads the exported CSV snapshot.

---

## 21. Limitations and risks

| Risk | Impact | Mitigation |
|---|---|---|
| OCR accuracy on scanned Gazette pages | Wrong article boundaries | Preprocessing, confidence scoring, human verification of the operation seed |
| Text-layer reversal not detected | Garbled text silently included | Reversal score + quality flag + tests |
| Corpus too small | Weak statistical claims | Add the chain; report coverage explicitly; avoid population claims |
| Duplicate documents | Double counting | Hash + natural-key dedup, alias seed |
| Effective-date ambiguity | Wrong version ordering | Record order explicitly; flag same-day amendments |
| Scope creep | Unfinished project | MVP boundaries in §4.4; walking skeleton first |
| Single maintainer | Bus factor | Documentation, seeds, and runbook in the repo |

---

## 22. Roadmap and status

| Phase | Deliverable | Status |
|---|---|---|
| **0. Understand** | problem statement, lineage | Done |
| **1. dbt foundation** | staging models | Done |
| **2. Dimensional model** | `dim_document`, `dim_document_version`, `fct_article` | Done |
| **3. Parsing and quality** | article splitter, 32 pytest contract tests | Done; no separate quality table |
| **4. Version chain** | seed, `int_law_version`, SCD2 timeline | Done; article-level diff not built |
| **5. Marts and dashboard** | 4 marts, 4-tab dashboard | Done |
| **6. Orchestration and docs** | 8-task DAG, `dbt build` gate, documentation | Done |
| — | OCR for the 8 scanned chain documents | Not built |
| — | amendment text diff and impact score | Not built |

The two unbuilt items are deliberate, not overdue. They need text the archive
does not provide in machine-readable form, and adding them would change data
acquisition, not just the warehouse. §9.8 records what would unblock each one.

---

## 23. Glossary

| Arabic | Transliteration | English | Note |
|---|---|---|---|
| قانون | qanun | law | Primary legislation |
| لائحة تنفيذية | laeiha tanfiziya | executive regulation | Implements a law |
| قرار | qarar | decision / decree | Presidential or ministerial |
| اتفاقية | ittifaqiya | international agreement | Treaty |
| مادة | madda | article | The analytical grain |
| فقرة | fiqra | paragraph | Sub-unit of an article |
| بند | band | item / clause | Sub-unit of a paragraph |
| مكرر | mukarrar | repeated ("bis") | Inserted article sharing a number |
| تعديل | ta'dil | amendment | The operation |
| يستبدل | yustabdal | is replaced | Operation keyword |
| يضاف | yudaf | is added | Operation keyword |
| يلغى | yulgha | is repealed | Operation keyword |
| الجريدة الرسمية | al-jarida al-rasmiya | Official Gazette | Publication venue |
| ساري | sari | in force | Status |
| معدل | mu'addal | amended | Status |
| ملغى | mulgha | repealed | Status |
| تاريخ العمل به | tarikh al-amal bihi | effective date | Drives SCD2 |

---

## 24. Defense notes

### 24.1 The elevator pitch (30 seconds)

> Egyptian laws are amended by separate documents and never re-published in
> consolidated form. Qanun Pulse is a local data warehouse that takes a curated
> sample of the Manshurat Qanuniya archive, normalises its Arabic text, splits
> documents into articles, and models the amendment chain as dated version
> windows and typed relations. It answers what was in force on a date, what text
> we actually hold, and who changed what — and it says "unknown" when the archive
> does not say.

### 24.2 Questions you should expect

**"Why is this a data warehouse and not a scraper?"**
Because it has layers, declared grain, tested transformations, SCD2 history and
a serving layer. A scraper produces files; this produces a queryable, versioned
model with lineage.

**"Why dbt?"**
Because the transformation logic is SQL that needs tests, documentation and
lineage. dbt gives all three, and `dbt build` makes tests gate publication.

**"Why not store the consolidated text directly?"**
Because then the history is lost, and history is the product. SCD2 rows answer
"what was in force on date X" for any X.

**"Why is the text incomplete?"**
Eight of the nine chain documents have no usable text. The warehouse records
them, counts them, and excludes them from text metrics. The claim is not
"complete corpus"; it is "honest coverage with provenance".

**"What happens when a document has no text?"**
It stays in `dim_document` with `text_available = false` and zero articles. It
appears in the coverage KPI; nothing disappears silently.

**"Why is there no article-level diff?"**
The amending laws are mostly scans, so there is no machine-readable text to
diff. The chain's dates and edges are known; §9.8 says what would unblock it.

**"What would you do with more time?"**
OCR the eight scanned documents, add a verified article-level operation seed,
then build `int_article_diff` and the impact fact. Incremental dbt models and a
public API come after that.

### 24.3 What to demo, in order

1. Coverage tab — 32 documents, 24 with text, 396 articles; point at the eight
   zero bars.
2. Version timeline — pick 3/2005, show six windows; set as-of 2016-01-01 and get
   56/2014.
3. Version timeline — pick 1316/2005, set a late date, show the "indeterminate"
   warning for 1120/2024.
4. Amendments tab — 16 edges, 8 stored and 8 derived.
5. `dbt test --select tag:invariant` — six invariants, all pass.

---

## 25. References

- **Manshurat Qanuniya** — https://manshurat.org — open-access Arabic legal archive, Law and Society Research Unit, The American University in Cairo.
- **Egyptian Official Gazette** (*الجريدة الرسمية*) — original publication venue for all documents.
- **dbt documentation** — https://docs.getdbt.com
- **Apache Airflow documentation** — https://airflow.apache.org/docs
- **PostgreSQL `pg_trgm`** — https://www.postgresql.org/docs/current/pgtrgm.html
- **Unicode NFKC normalisation** — https://unicode.org/reports/tr15/
- **Tesseract OCR** — https://tesseract-ocr.github.io

---

*This document describes the implemented warehouse and the design it came from.
§9 and §10 describe what is built, §9.8 lists what is deliberately not built,
and §7.4 is the capability map.*
