{{ config(tags=['invariant']) }}
-- I2: valid_to is an observed effective_on, 9999-12-31, or null.
select iv.base_doc_id, iv.version_doc_id, iv.valid_to
from {{ ref('int_law_version') }} iv
where iv.valid_to is not null
  and iv.valid_to <> date '9999-12-31'
  and not exists (
      select 1 from {{ ref('stg_document_versions') }} v
      where v.effective_on = iv.valid_to
  )