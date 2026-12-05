{{ config(tags=['invariant']) }}
-- I3: windows are contiguous, and end_status agrees with valid_to and position.
-- known   -> valid_to = next valid_from
-- open    -> valid_to = 9999-12-31 and it is the last version
-- unknown -> valid_to is null (successor undated, or this version undated)
with v as (
    select
        base_doc_id,
        version_no,
        date_status,
        end_status,
        valid_from,
        valid_to,
        lead(date_status) over w as next_date_status,
        lead(valid_from)  over w as next_valid_from,
        row_number() over (partition by base_doc_id order by version_no desc) as rn_desc
    from {{ ref('int_law_version') }}
    window w as (partition by base_doc_id order by version_no)
)
select *
from v
where (end_status = 'known'   and valid_to is distinct from next_valid_from)
   or (end_status = 'open'    and (valid_to <> date '9999-12-31' or rn_desc <> 1))
   or (end_status = 'unknown' and (valid_to is not null or next_date_status = 'known'))
   or (date_status = 'unknown' and (valid_from is not null or end_status <> 'unknown'))