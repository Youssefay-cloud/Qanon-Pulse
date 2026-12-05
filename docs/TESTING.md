# Testing strategy

Three layers, each answering a different question.

| Layer | Location | Runs against | What it proves |
|---|---|---|---|
| Source contract | `tests/test_amendment_chains.py` | seed JSON | 9 documents / 8 edges, unique ids and natural keys, ISO dates, effective >= issue, edges reference real documents, no duplicate or self edges, missing text explained |
| Column contract | `dbt/models/**/schema.yml` | staging + marts | unique and non-null keys, accepted values, referential integrity between facts, versions and documents |
| Business invariants | `dbt/tests/assert_*.sql` | intermediate + staging | the SCD2 timeline is legally coherent |

## Invariants

| ID | Test | Claim | Failure means |
|---|---|---|---|
| I1 | `assert_no_invented_start_dates` | `valid_from` equals the seed's `effective_on` | the model computed a date instead of copying a fact |
| I2 | `assert_no_invented_end_dates` | `valid_to` is an observed date, `9999-12-31`, or null | an end date exists that no document states |
| I3 | `assert_version_windows_contiguous` | windows touch; `end_status` matches `valid_to` | overlap, gap, or backwards window |
| I4 | `assert_one_current_version` | exactly one current version per chain | two open versions, or none |
| I5 | `assert_seed_rows_landed` | raw document count equals staging count | ingest dropped rows |
| I6 | `assert_catalog_natural_key_unique` | `(law_number, year)` unique | `dim_document` will fan out |

## Running

| Command | Covers |
|---|---|
| `.venv\Scripts\python.exe -m pytest -q` | source contract (no database) |
| `dbt test` | column contract + invariants |
| `dbt test --select tag:invariant` | I1-I6 only |
| `dbt build` | run + all tests, gated |

Failing rows are stored in `<schema>_dbt_test__audit` (`+store_failures: true`), so a failure tells you *which rows* broke, not just that something did.

## Rules this suite enforces

1. Dates are facts; windows are derivations.
2. A version is ordered by effective date, never by document number.
3. An undated version gets a null window and `date_status = 'unknown'`; it is never placed on the timeline by guessing.
4. Every fact resolves to a document; only chain members resolve to a version.