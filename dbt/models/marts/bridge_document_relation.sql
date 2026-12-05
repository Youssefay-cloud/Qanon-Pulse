-- Stored edges plus derived inverses (never stored twice in the seed).
-- Both doc_id (traceability to the seed) and document_key (warehouse key)
-- are exposed so every mart joins on the same natural key.

with edges as (
    select source_doc_id, target_doc_id, relation_type, evidence
    from {{ ref('stg_document_relations') }}
),

docs as (
    select
        doc_id,
        doc_number || '/' || doc_year as document_key
    from {{ ref('stg_document_versions') }}
),

keyed as (
    select
        e.source_doc_id,
        e.target_doc_id,
        e.relation_type,
        e.evidence,
        s.document_key as source_document_key,
        t.document_key as target_document_key
    from edges e
    join docs s on s.doc_id = e.source_doc_id
    join docs t on t.doc_id = e.target_doc_id
)

select
    ('x' || substr(md5(source_doc_id || '>' || target_doc_id || ':' || relation_type), 1, 15))::bit(60)::bigint as relation_sk,
    source_document_key,
    target_document_key,
    source_doc_id,
    target_doc_id,
    relation_type,
    evidence,
    false as is_derived
from keyed

union all

select
    ('x' || substr(md5(target_doc_id || '>' || source_doc_id || ':amended_by'), 1, 15))::bit(60)::bigint,
    target_document_key,
    source_document_key,
    target_doc_id,
    source_doc_id,
    'amended_by',
    evidence,
    true
from keyed
where relation_type = 'amends'

union all

select
    ('x' || substr(md5(target_doc_id || '>' || source_doc_id || ':regulates'), 1, 15))::bit(60)::bigint,
    target_document_key,
    source_document_key,
    target_doc_id,
    source_doc_id,
    'regulates',
    evidence,
    true
from keyed
where relation_type = 'has_regulation'