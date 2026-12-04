-- One row per document we can either read or date:
--   24 corpus documents UNION 9 chain documents = 32 (1120/2024 is both).
-- Catalog-only documents are excluded: nothing joins to them yet.
-- Surrogate key rule: md5 of the natural key 'number/year'. Never change it.

with corpus as (
    select distinct
        law_number  as doc_number,
        year::int   as doc_year
    from {{ ref('stg_articles_unified') }}
),

chain as (
    select
        doc_number,
        doc_year,
        doc_id,
        doc_type,
        role,
        title_ar,
        issued_on,
        effective_on,
        pages,
        text_available
    from {{ ref('stg_document_versions') }}
),

catalog as (
    select
        law_number as doc_number,
        year       as doc_year,
        title,
        source_url
    from {{ ref('stg_law_catalog') }}
),

keys as (
    select doc_number, doc_year from corpus
    union
    select doc_number, doc_year from chain
)

select
    ('x' || substr(md5(k.doc_number || '/' || k.doc_year), 1, 15))::bit(60)::bigint as document_sk,
    k.doc_number || '/' || k.doc_year                                                as document_key,
    k.doc_number,
    k.doc_year,
    coalesce(c.title, ch.title_ar)                                                   as title_ar,
    case
        when c.title is not null     then 'catalog'
        when ch.title_ar is not null then 'chain'
        else 'missing'
    end                                                                              as title_source,
    coalesce(ch.doc_type, case when c.doc_number is not null then 'law' end, 'unknown') as doc_type,
    ch.role,
    ch.issued_on,
    ch.effective_on,
    ch.pages,
    ch.text_available,
    (ch.doc_id is not null)                                                          as in_chain,
    c.source_url
from keys k
left join catalog c  on c.doc_number  = k.doc_number and c.doc_year  = k.doc_year
left join chain   ch on ch.doc_number = k.doc_number and ch.doc_year = k.doc_year