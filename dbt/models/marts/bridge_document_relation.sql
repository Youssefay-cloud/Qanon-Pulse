-- Stored direction plus derived inverses (never stored twice in the seed).

with edges as (
    select source_doc_id, target_doc_id, relation_type, evidence
    from {{ ref('stg_document_relations') }}
)

select
    ('x' || substr(md5(source_doc_id || '>' || target_doc_id || ':' || relation_type), 1, 15))::bit(60)::bigint as relation_sk,
    source_doc_id,
    target_doc_id,
    relation_type,
    evidence,
    false as is_derived
from edges

union all

select
    ('x' || substr(md5(target_doc_id || '>' || source_doc_id || ':amended_by'), 1, 15))::bit(60)::bigint,
    target_doc_id,
    source_doc_id,
    'amended_by',
    evidence,
    true
from edges
where relation_type = 'amends'

union all

select
    ('x' || substr(md5(target_doc_id || '>' || source_doc_id || ':regulates'), 1, 15))::bit(60)::bigint,
    target_doc_id,
    source_doc_id,
    'regulates',
    evidence,
    true
from edges
where relation_type = 'has_regulation'