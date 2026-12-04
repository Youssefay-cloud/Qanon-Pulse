-- SCD2 dimension: one row per version window.
-- version_sk is a deterministic hash, so reruns produce the same keys.

select
    ('x' || substr(md5(version_doc_id || '|' || version_no::text), 1, 15))::bit(60)::bigint as version_sk,
    ('x' || substr(md5(base_doc_id), 1, 15))::bit(60)::bigint as document_sk,
    base_doc_id,
    version_doc_id,
    version_no,
    date_status,
    valid_from,
    valid_to,
    is_current,
    is_amendment
from {{ ref('int_law_version') }}