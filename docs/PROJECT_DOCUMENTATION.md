# Qanun Pulse

### A legal-document data warehouse for Egyptian legislation

| | |
|---|---|
| **Project type** | Graduation project — Data Engineering / Data Warehousing |
| **Domain** | Egyptian legislation (Arabic) |
| **Primary source** | [manshurat.org](https://manshurat.org) — open-access Arabic legal database |
| **Stack** | PostgreSQL · dbt · Apache Airflow · Streamlit · Docker · Azure |
| **Document version** | 1.0 |
| **Last updated** | 22 November 2026 |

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

It ingests laws, regulations and decisions from the open-access archive *Manshurat Qanuniya*, repairs the Arabic text that PDF extraction destroys, splits each document into articles, and then does something no public Egyptian legal website does well: **it treats amendments as data**.

An amendment is not a separate document that sits next to the law. It is an *operation* on a specific article of a specific law, with a date. Qanun Pulse models those operations explicitly, so it can answer:

> *What did Article 11(2) of the Competition Law actually say on 1 January 2023, and what did it say before Law 175/2022 changed it?*

The answer comes from a warehouse with a star schema, tested transformations, an orchestrated pipeline, and a dashboard designed for people who do not write SQL.

**In one sentence:** Qanun Pulse turns a pile of scanned, unlinked legal PDFs into a queryable, versioned, quality-scored legal knowledge base.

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

1. **Make the corpus visible.** Every document in the source archive appears in the warehouse, including the ones whose text could not be extracted — flagged, not deleted.
2. **Make amendments queryable.** At least one complete amendment chain is reconstructed at article level, with a verifiable before/after diff.
3. **Make quality measurable.** Every document carries quality scores and explicit failure reasons.
4. **Make it usable without SQL.** A non-technical visitor can answer the three core questions in under two minutes.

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
| OCR of the entire national archive | Time and cost; the MVP proves the pipeline on one chain |
| Automatic extraction of amendment operations for every document | Accuracy too low; a verified seed is used instead (see §12.2) |
| Dashboard authentication / multi-tenant users | Single-user academic deployment |
| Real-time ingestion | The corpus changes slowly; a batch schedule is correct |
| Translation to English | Out of scope; the domain is Arabic |

---

## 5. Who uses it

### 5.1 Personas

| Persona | Need | What they use |
|---|---|---|
| **Law student** | "What does this article say now?" | Document explorer, before/after diff |
| **Lawyer / legal researcher** | "Which amendments touched this law, and when?" | Amendment timeline, impact ranking |
| **Journalist** | "Which laws changed most this year?" | Corpus overview, impact scores |
| **Policy analyst** | "Is the language of legislation getting denser?" | Text metrics, cross-domain comparison |
| **Data engineer / examiner** | "Is this pipeline trustworthy?" | Data quality page, dbt docs, tests |

### 5.2 User stories (acceptance criteria)

- *As a visitor*, I can see how many documents the warehouse holds, by type and year, **including documents with no extractable text**.
- *As a researcher*, I can open one law and see its amendment chain in chronological order.
- *As a lawyer*, I can pick two versions of the same article and read them side by side with a similarity score.
- *As an examiner*, I can see, per document, why its text quality is low and what stage failed.
- *As a maintainer*, I can rebuild the whole warehouse from source with one command.

---

## 6. What the project does, end to end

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

---

## 7. Architecture

### 7.1 Design principles

1. **Immutable raw layer.** Whatever arrives from the source is stored unchanged. Every later layer can be rebuilt.
2. **One grain per table.** Each fact table declares its grain in one sentence, and nothing violates it.
3. **Normalise late, normalise once.** Text is cleaned in one place (`staging`), not scattered across scripts.
4. **Flag, do not drop.** A document that fails extraction stays in the warehouse with `quality_status = 'failed'` and a reason.
5. **Tested marts only.** The dashboard reads from `marts`, never from `raw`.
6. **Everything is code.** Schemas, seeds, tests and orchestration live in the repository.

### 7.2 Layered architecture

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

### 7.4 Current implementation vs. target

The repository today implements a simplified version of this design. This table is the honest map.

| Capability | Today | Target |
|---|---|---|
| Ingestion | `ingestion/ingest.py`: JSON → `laws`, `articles` | `raw.*` with file metadata and relations |
| Arabic repair | `reshaping_data/reshape.py` (one-off script) | `staging` model, versioned and tested |
| Article splitting | `transform/split_articles.py` → `articles_normalized` | `stg_articles` in dbt |
| Metrics | 3 pandas scripts → 3 tables | `fct_article` + dbt metrics in marts |
| Orchestration | Airflow DAG, 6 tasks | DAG + `dbt build` task |
| Data quality | Ad-hoc exclusion of law 258 in code | `stg_quality_checks` + dbt tests |
| Versioning | — | SCD2 + amendment operations |
| Amendment graph | — | `bridge_document_relation` |
| Serving | One Streamlit page reading `metrics.csv` | Four pages reading `marts` |
| Tests | A few Arabic text tests | dbt tests + pytest |
| Deployment | Azure Container Apps + Flexible Server | Same, plus dbt in the image |

### 7.5 Component diagram

```mermaid
flowchart LR
    S[manshurat.org] --> A[acquire.py]
    A --> R[(raw)]
    R --> E[extract.py<br/>text layer or OCR]
    E --> P[repair + segment]
    P --> ST[(staging)]
    ST --> D[dbt models]
    D --> C[(core)]
    D --> V[(int / versioning)]
    D --> M[(marts)]
    M --> UI[Streamlit]
    M --> CSV[metrics.csv snapshot]
    AF[Airflow DAG] -.orchestrates.-> A
    AF -.orchestrates.-> E
    AF -.orchestrates.-> D
```

### 7.6 Why these choices

| Choice | Alternative | Why this one |
|---|---|---|
| PostgreSQL | MongoDB | The problem is relational (versions, joins, referential integrity) |
| dbt | Hand-written pandas | Tests, lineage, docs and SQL models in one tool |
| Star schema | One wide table | Amendments and article-level grain need joins, not columns |
| Airflow | Cron + shell | Visible dependencies, retries, failure handling |
| Streamlit | React app | Fastest path to a data app; already in the stack |
| CSV snapshot for serving | Live DB connection | Dashboard survives database shutdown (cost control) |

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

**Currently in the repository (10 documents, 5 with text):**

| # | Document | Type | No./Year | Pages | Text source | In analytics |
|---|---|---|---|---|---|---|
| 1 | قانون الإجراءات الجنائية | Law | 174/2025 | 137 | scanned, no text | no |
| 2 | قانون العمل الجديد | Law | 14/2025 | 110 | broken text layer | yes |
| 3 | تشكيل الحكومة الجديدة | Presidential decree | 258/2024 | 5 | clean text layer | yes |
| 4 | تفويض رئيس الوزراء | Presidential decree | 304/2024 | 4 | broken text layer | yes |
| 5 | تعديل اللائحة التنفيذية لقانون حماية المنافسة | Regulation amendment | 1120/2024 | 11 | broken text layer | yes |
| 6 | اللائحة التنفيذية لقانون إلغاء الإعفاءات الضريبية | Regulation | 242/2024 | 4 | OCR layer | yes |
| 7 | اتفاق المظلة مع شركاء التنمية | International agreement | 143/2017 | — | no text | no |
| 8 | الاتفاق الفرعي مع كندا | International agreement | 94/2017 | — | no text | no |
| 9 | تنظيم مراكز الإعلانات الهاتفية | Ministerial decision | 4746/2026 | — | no text | no |
| 10 | تحول شركة مصر للهيدروجين الأخضر | Ministerial decision | 25/2024 | 3 | broken text layer | yes |

> **Finding:** 5 of 10 documents have no usable text and silently vanish from the dashboard. This is the single largest quality defect in the current pipeline.

**The amendment chain to add (8 documents):**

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

## 9. Data model

### 9.1 Grain statements

The most important sentences in the project:

| Table | Grain |
|---|---|
| `fct_article` | **one row per article, per document, per version** |
| `dim_document` | one row per published document |
| `dim_document_version` | one row per document per effective period |
| `fct_amendment_impact` | one row per amendment operation |
| `mart_corpus_overview` | one row per document |

If a number cannot be attached to one of these grains, it belongs in a different table.

### 9.2 Star schema

```mermaid
erDiagram
    dim_document_type ||--o{ dim_document : classifies
    dim_source        ||--o{ dim_document : publishes
    dim_date          ||--o{ dim_document : "issued / effective"
    dim_document      ||--o{ fct_article : contains
    dim_document      ||--o{ dim_document_version : "has versions"
    dim_document_version ||--o{ fct_article : "text of"
    dim_document      ||--o{ bridge_document_relation : "source"
    dim_document      ||--o{ bridge_document_relation : "target"
    fct_article       ||--o{ fct_amendment_impact : "changed by"
```

### 9.3 Table catalog

#### Dimensions

| Table | Key | Main attributes |
|---|---|---|
| `dim_document` | `document_sk` | natural key (`doc_number`, `doc_year`), title, type, issuer, sector, status, issue date, effective date, source URL, file hash |
| `dim_document_type` | `document_type_sk` | Arabic label, English label, family (`law`, `regulation`, `decision`, `agreement`) |
| `dim_source` | `source_sk` | archive name, URL, retrieval date, licence note |
| `dim_date` | `date_sk` | day, month, quarter, year, hijri year (optional) |
| `dim_document_version` | `version_sk` | document, version number, valid from, valid to, is_current, superseded by |

#### Facts

| Table | Grain | Measures |
|---|---|---|
| `fct_article` | article × version | word count, char count, sentence count, avg sentence length, long-word ratio, term matches, term density |
| `fct_amendment_impact` | amendment operation | similarity before/after, chars added/removed, articles touched, impact score, confidence |

#### Bridges and intermediate

| Table | Purpose |
|---|---|
| `bridge_document_relation` | typed edges: `amends`, `amended_by`, `has_regulation`, `replaces`, `repealed_by` |
| `stg_quality_checks` | one row per document per check, with pass/fail and value |
| `int_law_version` | ordered list of versions with effective dates |
| `int_consolidated_article` | article text after applying operations up to a version |
| `int_article_diff` | before/after text, similarity, change type |

#### Seeds (human-verified)

| Seed | Purpose |
|---|---|
| `amendment_operations.csv` | verified operations: target article, operation type, payload, source page, confidence |
| `legal_terms.csv` | controlled vocabulary for term-density metrics |
| `document_aliases.csv` | manual mapping for duplicates and archive typos |

### 9.4 Why surrogate keys

Natural keys in this domain are unstable: a document can be re-published, duplicated, or mis-numbered (see the `5/2005` typo). Surrogate keys let the warehouse absorb those corrections without rewriting every fact row. The natural key is kept as a separate, tested column.

### 9.5 SCD2 for document versions

A law is a slowly changing dimension with an unusual property: **history is the point**. Type 2 is therefore mandatory, not optional.

```
version_sk | document_sk | version_no | valid_from | valid_to   | is_current | text_hash
-----------+-------------+------------+------------+------------+------------+----------
       101 |         42  |          1 | 2005-05-16 | 2008-06-23 | false      | a91f…
       102 |         42  |          2 | 2008-06-23 | 2008-06-22 | false      | 7c02…
       103 |         42  |          3 | 2014-07-03 | 2019-04-09 | false      | 31de…
       104 |         42  |          4 | 2019-04-09 | 2022-12-30 | false      | 55aa…
       105 |         42  |          5 | 2022-12-30 | 9999-12-31 | true       | b0e1…
```

Rules:

- `valid_from` = the amendment's effective date.
- `valid_to` = the next version's `valid_from`, or `9999-12-31` for the current version.
- Exactly one row per document may have `is_current = true` (tested).
- Periods must not overlap (tested).

### 9.6 Amendment graph

`bridge_document_relation` stores the edges discovered on the relations pages:

| source_document | target_document | relation_type | evidence |
|---|---|---|---|
| 190/2008 | 3/2005 | `amends` | relations page |
| 3/2005 | 190/2008 | `amended_by` | inverse, derived |
| 1316/2005 | 3/2005 | `regulates` | «له لائحة تنفيذية» |
| 1120/2024 | 1316/2005 | `amends` | relations page |

The inverse edges are generated by dbt, not stored twice in the source. This is a small but examinable modelling decision.

### 9.7 Why not one wide table

A single table would need one column per amendment — unbounded, and wrong as soon as a second chain appears. It would also force the article grain and the document grain into the same row, which is the classic grain violation: document-level totals would be repeated on every article row and double-counted in any aggregate.

---

## 10. Pipeline stages

| # | Stage | Input | Output | Why it exists |
|---|---|---|---|---|
| 1 | **Acquire** | URL list | `raw.documents`, `raw.document_files`, `raw.document_relations` | Freeze the source |
| 2 | **Extract** | PDF bytes | `raw.extracted_text` (page-level) | Turn pixels into text |
| 3 | **Repair** | raw text | logical-order, normalised text | Make Arabic machine-readable |
| 4 | **Segment** | document text | `stg_articles` | Create the analytical grain |
| 5 | **Assess** | text + metadata | `stg_quality_checks` | Detect and expose failure |
| 6 | **Model** | staging | `core.*` | Star schema |
| 7 | **Link** | relations + parsed operations | `bridge_document_relation`, `seed_amendment_operation` | Build the graph |
| 8 | **Version** | base text + operations | `int_law_version`, `int_consolidated_article` | Reconstruct history |
| 9 | **Diff** | consecutive versions | `int_article_diff` | Measure change |
| 10 | **Score** | diffs + dates | `fct_amendment_impact` | Rank disruption |
| 11 | **Publish** | core + int | `marts.*` | Shape for answers |
| 12 | **Serve** | marts | Streamlit pages | Deliver value |

### 10.1 Stage detail

**1. Acquire** — reads a manifest of document URLs; stores HTML metadata, the relations page, and the PDF; records SHA-256 and retrieval timestamp. *Idempotent by hash.*

**2. Extract** — two strategies:
- *Text layer present and sane* → `pdfplumber` / `pypdfium2` extraction.
- *Scanned* → render at 300–400 dpi and OCR with Tesseract (`ara`).

The strategy is chosen automatically by a probe: characters per page, image count, Arabic ratio.

**3. Repair** — the hard part; see §11.

**4. Segment** — splits on article headers (`المادة`, `مادة`), rejecting cross-references (`المادة 143 من هذا القانون`). Produces `article_number`, `article_text`, `part` (for `مكرر`).

**5. Assess** — computes the quality checks in §18.2 and assigns `quality_status ∈ {good, partial, failed}`.

**6. Model** — dbt builds dimensions and the article fact from staging.

**7. Link** — dbt ingests the verified operation seed and the relations bridge.

**8. Version** — applies operations cumulatively, ordered by effective date; materialises one row per article per version.

**9. Diff** — self-joins consecutive versions and computes similarity (`pg_trgm`), plus structural change type.

**10. Score** — computes the impact score (§12.5).

**11–12. Publish and serve** — marts and Streamlit.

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

If reversing the text increases the count of known Arabic legal markers (`المادة`, `قانون`, `مادة`), the document is marked `reversed = true`. The decision is stored in `stg_quality_checks` so it is auditable.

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
4. **Stronger engine** — Azure AI Document Intelligence (Arabic `prebuilt-read`, per-word confidence) as a fallback; the Azure CLI and credit are already available.
5. **Human verification** — acceptable here because the operation list is small (~20 operations), not thousands of pages.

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
4. A metric computed on `quality_status = 'failed'` text is flagged, never silently included.

---

## 14. Technology stack

| Layer | Tool | Version | Role | Why |
|---|---|---|---|---|
| Database | PostgreSQL | 18 | Warehouse | Relational, `pg_trgm`, mature |
| Transform | dbt-core + dbt-postgres | latest | SQL models, tests, docs | Industry standard, examinable |
| Orchestration | Apache Airflow | 3.x (standalone) | DAG, retries | Already in the stack |
| Extraction | pdfplumber, pypdfium2 | — | PDF text + rendering | Pure Python, no system deps |
| OCR | Tesseract | 5.4 (`ara`) | Scanned documents | Free, local, installed |
| Language | Python | 3.13+ | Ingestion, parsing | Existing codebase |
| Dataframes | pandas | 3.x | Light transformation | Existing codebase |
| DB access | SQLAlchemy, psycopg2 | 2.x / 2.9 | Connections | Existing codebase |
| Dashboard | Streamlit + Plotly | 1.67 / 7.x | Serving | Fast, already used |
| Containers | Docker Compose | v2.20+ | Local stack | Reproducible |
| Registry | Azure Container Registry | Basic | Images | Student credit |
| Hosting | Azure Container Apps | min 0 replicas | Dashboard | Scale to zero |
| Database (cloud) | Azure Database for PostgreSQL | Flexible, B1ms | Cloud warehouse | Student credit |

**Cost posture:** the database is the main cost; it is stopped when idle, and the dashboard serves a CSV snapshot so it keeps working while the database is off.

---

## 15. Repository layout

```
Qanun Pulse/
├── data/
│   └── reshaped_laws.json          # current corpus (10 documents)
├── ingestion/
│   ├── ingest.py                   # JSON → laws, articles
│   └── Dockerfile
├── reshaping_data/
│   └── reshape.py                  # bidi + presentation-form repair (one-off)
├── transform/
│   ├── arabic_text.py              # character normalisation
│   ├── split_articles.py           # article segmentation
│   ├── metrics_structure.py        # structural metrics
│   ├── metrics_text.py             # readability metrics
│   ├── metrics_terms.py            # legal-term density
│   ├── export_dashboard_data.py    # metrics → CSV
│   ├── io.py                       # DB helpers
│   └── METRICS.md                  # metric definitions
├── airflow/
│   └── dags/qanon_pipeline.py      # the DAG
├── dashboard/
│   ├── app.py                      # Streamlit (single page today)
│   └── data/metrics.csv            # serving snapshot
├── tests/                          # pytest
├── docs/
│   └── PROJECT_DOCUMENTATION.md    # this file
├── docker-compose.yaml
├── pyproject.toml
├── .env.example
└── README.md
```

**Target additions:**

```
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── models/
│   │   ├── staging/                # stg_documents, stg_articles, stg_quality
│   │   ├── core/                   # dim_*, fct_article, bridge_*
│   │   ├── intermediate/           # int_law_version, int_consolidated_article
│   │   └── marts/                  # mart_*
│   ├── seeds/                      # amendment_operations.csv, legal_terms.csv
│   └── tests/                      # singular tests
├── acquisition/
│   ├── manifest.csv                # document URLs to fetch
│   ├── acquire.py
│   ├── extract.py
│   └── ocr.py
└── docs/
    ├── data_dictionary.md
    ├── kpi_definitions.md
    └── runbook.md
```

---

## 16. Running the project

### 16.1 Prerequisites

- Docker with Compose v2.20+
- Python 3.13 and `uv` (for tests and dbt)
- Azure CLI (only for the cloud edition)

### 16.2 Local, current pipeline

```bash
git clone https://github.com/Youssefay-cloud/Qanon-Pulse.git
cd Qanon-Pulse
cp .env.example .env.local        # then edit the values
docker compose --env-file .env.local up -d --build
```

| Service | URL |
|---|---|
| Airflow | http://localhost:8081 |
| Dashboard | http://localhost:8501 |
| pgAdmin | http://localhost:5050 |

Trigger `qanun_pulse_pipeline` and wait for green tasks.

### 16.3 With dbt (target)

```bash
uv venv .venv-dbt --python 3.12
.venv-dbt\Scripts\Activate.ps1
uv pip install dbt-postgres

# in dbt/
dbt debug
dbt build
dbt docs generate && dbt docs serve
```

### 16.4 Tests

```bash
uv run pytest
```

### 16.5 Rebuilding from scratch

```bash
docker compose down -v            # drop volumes
docker compose --env-file .env.local up -d --build
# trigger DAG → dbt build → dashboard refresh
```

A clean rebuild must produce identical row counts and identical metric values. That is the reproducibility test.

---

## 17. Dashboard specification

### 17.1 Page 1 — Corpus overview

**Question:** *What is in the warehouse?*

- KPI cards: documents, articles, types, years covered, **documents with usable text**, coverage %.
- Bar chart: documents per type and per year.
- Timeline: issue dates.
- **Coverage warning banner** listing documents excluded from text analytics and why.

### 17.2 Page 2 — Document explorer

**Question:** *What does this document contain?*

- Search and filter by type, year, status.
- Document card: metadata, quality badge, source link.
- Article table with word counts; click to read.
- Amendment chain for the selected document.

### 17.3 Page 3 — Amendment impact

**Question:** *What changed, and how much?*

- Timeline of the selected chain.
- Side-by-side before/after for one article.
- Similarity score and change type.
- Ranking table of amendments by impact score.
- Explicit confidence label on every diff.

### 17.4 Page 4 — Data quality

**Question:** *Can I trust this?*

- Quality matrix: document × check, with pass/fail.
- Reasons for failure (no text layer, OCR confidence, reversal unresolved, duplicate).
- OCR confidence distribution.
- Test results summary (dbt tests passed/failed).

### 17.5 Design rules

1. Every page answers **one** question, stated at the top.
2. Every chart has a sentence explaining what it shows.
3. Every number is traceable to a mart; no ad-hoc SQL in the app.
4. Empty states explain what to do, not just "no data".
5. The app connects with a **read-only** database role.

---

## 18. Testing and data quality

### 18.1 Test layers

| Layer | Tool | Examples |
|---|---|---|
| Unit | pytest | reversal detection, article splitting, digit mapping, ordinal mapping |
| Model | dbt | `unique`, `not_null`, `relationships`, `accepted_values` |
| Business rule | dbt singular tests | one current version per document; no overlapping periods; every fact joins to a dimension |
| End-to-end | Airflow + dbt | clean rebuild produces identical row counts |

### 18.2 Quality checks per document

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

Docker Compose: Postgres, pgAdmin, Airflow, dashboard. Profiles (`local`, `manual`) keep optional services out of the default run.

### 20.2 Cloud edition

| Component | Service | Notes |
|---|---|---|
| Dashboard | Azure Container Apps | `min-replicas 0` → scale to zero |
| Image registry | Azure Container Registry (Basic) | Dashboard image with baked CSV |
| Warehouse | Azure Database for PostgreSQL (Flexible, B1ms) | Main cost; stopped when idle |

Same code, same containers; only `DATABASE_URL` and `COMPOSE_PROFILES` change. The full CLI procedure is in the root `README.md`.

### 20.3 Cost control

- Stop the database when idle: `az postgres flexible-server stop …`
- Dashboard scales to zero.
- A $20 monthly budget with an 80 % alert.
- Delete the resource group when grading is finished.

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
| Azure cost | Credit exhaustion | Stop database, scale to zero, budget alert |
| Single maintainer | Bus factor | Documentation, seeds, and runbook in the repo |

---

## 22. Roadmap

| Phase | Deliverable | Done when |
|---|---|---|
| **0. Understand** | Lineage drawing, problem statement | You can explain every table and its source |
| **1. dbt foundation** | `stg_documents`, `stg_articles` | `dbt build` is green; lineage visible in docs |
| **2. Dimensional model** | `dim_*`, `fct_article` | Every fact joins cleanly; one real query answered from marts |
| **3. Parsing and quality** | `stg_quality_checks`, pytest suite | Documents rankable by quality; failures explained |
| **4. Version chain** | Seed, `int_law_version`, `int_article_diff` | Before/after diff visible for the Competition Law chain |
| **5. Marts and dashboard** | 3 marts, 4 pages | A non-technical person answers three questions unaided |
| **6. Orchestration and CI** | Updated DAG, GitHub Actions, docs | Clean clone runs end to end with three commands |

### Cut lines if time runs short

| Cut first | Never cut |
|---|---|
| Dashboard pages 3–4 | dbt tests |
| GitHub Actions | The article-level diff |
| Cloud deployment | Quality flags |
| Term-density metrics | The amendment seed |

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

> Egyptian laws are amended by separate documents and never re-published in consolidated form, so the current text of an article exists only in a lawyer's head. Qanun Pulse is a data warehouse that ingests those documents, repairs the Arabic text that PDF extraction breaks, splits them into articles, and models amendments as operations with effective dates. It reconstructs article-level versions and shows, for the first time in this corpus, exactly what changed and when — with a quality score attached to every claim.

### 24.2 Questions you should expect

**"Why is this a data warehouse and not a scraper?"**
Because it has layers, a star schema, declared grain, tested transformations, SCD2 history, and a serving layer. A scraper produces files; this produces a queryable, versioned model with lineage.

**"Why dbt?"**
Because the transformation logic is SQL that needs tests, documentation and lineage. dbt gives all three, and `dbt build` makes tests gate publication.

**"Why not store the consolidated text directly?"**
Because then the history is lost, and history is the product. Storing versions as SCD2 rows lets us answer "what did it say on date X" for any X.

**"Why is OCR accuracy acceptable?"**
It is not acceptable silently. It is measured, stored as confidence, and the operation seed is human-verified. The project's claim is not "perfect text"; it is "honest text with provenance".

**"What happens when a document has no text?"**
It stays in the warehouse with `quality_status = 'failed'`, appears in the coverage KPI, and is excluded from text metrics. Nothing disappears silently.

**"What would you do with more time?"**
Automate operation extraction with a confidence threshold and human review queue; add the full Penal Code and Constitution chains; incremental dbt models; a public API.

### 24.3 What to demo, in order

1. Corpus overview — show coverage, including the failed documents.
2. Open the Competition Law — show its six versions on a timeline.
3. Open Article 11(2) — show before/after with a similarity score.
4. Data quality page — show why one document failed and how you know.
5. `dbt docs` — show the lineage graph and the tests.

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

*This document describes both the implemented system and the target design. Sections marked "target" or "planned" are not yet built; the status table in §7.4 is the authoritative map.*
