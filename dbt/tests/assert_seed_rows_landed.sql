{{ config(tags=['invariant']) }}
-- I5: every seeded document row reached staging (no silent drop).
select raw_rows, staged_rows
from (
    select
        (select count(*) from {{ source('raw', 'raw_document_versions') }}) as raw_rows,
        (select count(*) from {{ ref('stg_document_versions') }}) as staged_rows
) x
where raw_rows <> staged_rows