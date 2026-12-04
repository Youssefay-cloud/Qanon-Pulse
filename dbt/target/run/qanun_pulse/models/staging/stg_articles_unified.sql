
  
    

  create  table "qanon_db"."staging"."stg_articles_unified__dbt_tmp"
  
  
    as
  
  (
    -- One row per article: pipeline + seed, matched on the normalized
-- article number. The seed wins on overlap.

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
    from "qanon_db"."public"."articles_normalized"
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
    from "qanon_db"."staging"."stg_seed_articles"
)
select * from pipeline p
where not exists (
    select 1 from seed s where s.article_key = p.article_key
)
union all
select * from seed
  );
  