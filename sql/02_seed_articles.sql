-- One row per seed article, flattened from raw_seed_records.
-- article_number_norm mirrors transform/article_numbers.py so the
-- seed can be joined to the pipeline on the same key.

drop view if exists staging.seed_articles;

create view staging.seed_articles as
select
    payload->>'record_id'        as record_id,
    payload->>'record_type'      as record_type,
    payload->>'domain'           as domain,
    payload->>'law_number'       as law_number,
    (payload->>'year')::int      as year,
    payload->>'law_title'        as law_title,
    payload->>'article_number'   as article_number,
    case
        -- plain number: strip leading zeros
        when payload->>'article_number' ~ '^[0-9]+$'
            then regexp_replace(payload->>'article_number', '^0+', '')
        -- the only three non-numeric seed values (verified 2026-12-03)
        when payload->>'article_number' = '11 مكرر'        then '11-1'
        when payload->>'article_number' = '18 مكرر'        then '18-1'
        when payload->>'article_number' = '18 مكرر ثانيًا' then '18-2'
        -- anything else: keep the original text, never drop a row
        else payload->>'article_number'
    end as article_number_norm,
    payload->>'text_ar'          as article_text,
    payload->>'text_status'      as text_status,
    payload->>'source_name'      as source_name,
    payload->>'source_url'       as source_url,
    payload->>'retrieved_on'     as retrieved_on
from raw_seed_records
where record_type = 'legal_article'
  and payload->>'law_number'     is not null
  and payload->>'year'           is not null
  and payload->>'year'           ~ '^[0-9]+$'
  and payload->>'article_number' is not null;