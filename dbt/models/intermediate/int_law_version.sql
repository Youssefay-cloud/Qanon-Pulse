-- One row per version of each base document, ordered by effective date.
-- Rule 1: versions are ordered by effective_on, never by document number.
-- Rule 2: a version with no effective date is marked 'unknown' and gets
--         NULL valid_from / valid_to. We never invent a date.

with edges as (
    select source_doc_id, target_doc_id
    from {{ ref('stg_document_relations') }}
    where relation_type = 'amends'
),

members as (
    -- base documents: a document that no amendment amends
    select
        v.doc_id   as base_doc_id,
        v.doc_id   as version_doc_id,
        v.effective_on,
        v.issued_on
    from {{ ref('stg_document_versions') }} v
    where not exists (select 1 from edges e where e.source_doc_id = v.doc_id)

    union all

    -- amendments belong to the document they amend
    select
        e.target_doc_id as base_doc_id,
        e.source_doc_id as version_doc_id,
        v.effective_on,
        v.issued_on
    from edges e
    join {{ ref('stg_document_versions') }} v on v.doc_id = e.source_doc_id
),

numbered as (
    select
        base_doc_id,
        version_doc_id,
        effective_on,
        issued_on,
        row_number() over (
            partition by base_doc_id
            order by effective_on nulls last, issued_on nulls last, version_doc_id
        ) as version_no,
        count(*) over (partition by base_doc_id) as version_count,
        lead(effective_on) over (
            partition by base_doc_id
            order by effective_on nulls last, issued_on nulls last, version_doc_id
        ) as next_effective_on
    from members
)

select
    base_doc_id,
    version_doc_id,
    version_no,
    case when effective_on is null then 'unknown' else 'known' end as date_status,
    effective_on as valid_from,
    case
        when effective_on is null then null
        -- a dated version followed by an UNDATED amendment has no known end
        when next_effective_on is null and version_no < version_count then null
        when next_effective_on is null then date '9999-12-31'
        else next_effective_on
    end as valid_to,
    -- 'open' means "still in force"; 'unknown' means "a successor exists but
    -- its effective date is not in the archive". Both have null valid_to,
    -- but only 'open' may be treated as current by an as-of query.
    case
        when effective_on is null then 'unknown'
        when next_effective_on is null and version_no < version_count then 'unknown'
        when next_effective_on is null then 'open'
        else 'known'
    end as end_status,
    (version_no = version_count) as is_current,
    (version_no > 1) as is_amendment
from numbered