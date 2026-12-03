-- One row per article, from two sources:
--   1. articles_normalized   (the existing pipeline, article_number_norm
--                             added by transform/article_numbers.py)
--   2. staging.seed_articles (flattened curated seed, Step 02)
-- Both sides are matched on the NORMALIZED article number, so
-- '11 مكرر' and '11-1' are the same article. The seed wins on overlap.

-- The view depends on articles_normalized, so the pipeline must drop
-- this view before it rebuilds the table (see transform/split_articles.py).
drop view if exists staging.articles_unified;

create view staging.articles_unified as
with pipeline as (
    select
        law_number::text || '/' || year                                as law_key,
        law_number::text || '/' || year || '/' || article_number_norm  as article_key,
        law_number::text                                                as law_number,
        year,
        article_number,
        article_number_norm,
        article_content                                                 as display_text,
        article_content                                                 as search_text,
        'pipeline'::text                                                as text_source,
        null::text                                                      as source_url,
        null::text                                                      as text_status
    from articles_normalized
),
seed as (
    select
        law_number || '/' || year                                       as law_key,
        law_number || '/' || year || '/' || article_number_norm         as article_key,
        law_number,
        year,
        article_number,
        article_number_norm,
        article_text                                                    as display_text,
        article_text                                                    as search_text,
        'seed'::text                                                    as text_source,
        source_url,
        text_status
    from staging.seed_articles
)
select * from pipeline p
where not exists (
    select 1 from seed s where s.article_key = p.article_key
)
union all
select * from seed;
