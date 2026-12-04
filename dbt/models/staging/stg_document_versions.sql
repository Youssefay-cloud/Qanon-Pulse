-- One row per document version, typed from the raw seed.
-- effective_on is the SCD2 anchor: date of legal effect, not issue.

select
    doc_id,
    doc_type,
    doc_number,
    doc_year,
    title_ar,
    role,
    issued_on::date          as issued_on,
    effective_on::date       as effective_on,
    pages,
    text_available,
    text_source,
    source_note
from {{ source('raw', 'raw_document_versions') }}