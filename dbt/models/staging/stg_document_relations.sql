-- One row per stored edge. Only the forward direction is stored;
-- inverse edges are derived downstream.

select
    source_doc_id,
    target_doc_id,
    relation_type,
    evidence
from {{ source('raw', 'raw_document_relations') }}