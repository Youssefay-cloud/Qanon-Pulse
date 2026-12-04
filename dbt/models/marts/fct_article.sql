-- One row per article. Article text is carried here as a degenerate dimension
-- so the dashboard reads marts only, never staging.
-- version_sk is NULL for documents outside the chain: 22 of 396 articles have
-- a known version window, the remaining 374 do not. That gap is the finding,
-- not a bug.

with articles as (
    select * from {{ ref('stg_articles_unified') }}
),

documents as (
    select document_sk, document_key from {{ ref('dim_document') }}
),

versions as (
    select version_sk, version_document_key from {{ ref('dim_document_version') }}
)

select
    ('x' || substr(md5(a.article_key), 1, 15))::bit(60)::bigint as article_sk,
    d.document_sk,
    v.version_sk,
    a.article_key,
    a.law_key                                                   as document_key,
    a.article_number,
    a.article_number_norm,
    a.text_source,
    a.text_status,
    a.display_text                                              as article_text,
    a.search_text,
    a.source_url,
    length(a.display_text)                                      as char_count,
    case
        when length(trim(a.display_text)) = 0 then 0
        else array_length(regexp_split_to_array(trim(a.display_text), '\s+'), 1)
    end                                                         as word_count
from articles a
join documents d        on d.document_key        = a.law_key
left join versions v    on v.version_document_key = a.law_key