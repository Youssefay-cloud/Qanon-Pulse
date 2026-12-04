-- One row per catalogued law: title and provenance lookup.
-- Not a dimension source: catalog-only documents have no articles and no
-- version window, so they would be rows nothing joins to.

select
    law_number,
    year::int            as year,
    title,
    source_url,
    source_authority,
    data_status,
    consolidation_status,
    priority_tier
from {{ source('raw', 'raw_law_catalog') }}