{{ config(tags=['invariant']) }}
-- I6: catalog (law_number, year) is unique, otherwise dim_document fans out.
select law_number, year, count(*) as rows
from {{ ref('stg_law_catalog') }}
group by 1, 2
having count(*) > 1