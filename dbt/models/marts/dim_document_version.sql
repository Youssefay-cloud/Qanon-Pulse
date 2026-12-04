-- SCD2 dimension: one row per version window.
-- document_sk points to the BASE document (the chain owner); that is what a
-- dashboard filters on. version_document_key identifies the version itself
-- and is what fct_article joins to.

with versions as (
    select * from {{ ref('int_law_version') }}
),

docs as (
    select
        doc_id,
        doc_number || '/' || doc_year as document_key
    from {{ ref('stg_document_versions') }}
)

select
    ('x' || substr(md5(v.version_doc_id || '|' || v.version_no::text), 1, 15))::bit(60)::bigint as version_sk,
    ('x' || substr(md5(base.document_key), 1, 15))::bit(60)::bigint                             as document_sk,
    v.base_doc_id,
    base.document_key                                                                            as base_document_key,
    v.version_doc_id,
    version_doc.document_key                                                                     as version_document_key,
    v.version_no,
    v.date_status,
    v.end_status,
    v.valid_from,
    v.valid_to,
    v.is_current,
    v.is_amendment
from versions v
join docs base        on base.doc_id        = v.base_doc_id
join docs version_doc on version_doc.doc_id = v.version_doc_id