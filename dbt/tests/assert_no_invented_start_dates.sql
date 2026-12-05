{{ config(tags=['invariant']) }}
-- I1: valid_from is the seed's effective_on, copied not computed.
select iv.version_doc_id, iv.valid_from as model_value, v.effective_on as seed_value
from {{ ref('int_law_version') }} iv
left join {{ ref('stg_document_versions') }} v on v.doc_id = iv.version_doc_id
where iv.valid_from is distinct from v.effective_on