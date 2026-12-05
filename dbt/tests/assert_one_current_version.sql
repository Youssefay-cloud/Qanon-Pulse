{{ config(tags=['invariant']) }}
-- I4: exactly one current version per chain.
select base_doc_id, count(*) filter (where is_current) as currents
from {{ ref('int_law_version') }}
group by 1
having count(*) filter (where is_current) <> 1