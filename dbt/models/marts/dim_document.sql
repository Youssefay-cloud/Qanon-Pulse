select
    ('x' || substr(md5(doc_id), 1, 15))::bit(60)::bigint as document_sk,
    doc_id,
    doc_type,
    doc_number,
    doc_year,
    title_ar,
    role,
    issued_on,
    effective_on,
    pages,
    text_available,
    text_source
from {{ ref('stg_document_versions') }}