import os

import pandas as pd

from transform.io import read_table

OUT_DIR = os.getenv("EXPORT_DIR", "dashboard/data")
KEYS = ["law_number", "year"]


def build_metrics_table(structure, text, terms, documents) -> pd.DataFrame:
    """One row per law: all text metrics plus warehouse attributes."""
    df = structure.merge(text, on=KEYS).merge(terms, on=KEYS)
    docs = documents[["document_key", "title_ar", "doc_type"]].copy()
    docs["law_number"] = docs["document_key"].str.split("/").str[0].astype(int)
    docs["year"] = docs["document_key"].str.split("/").str[1].astype(int)
    return df.merge(docs, on=KEYS)


def run():
    os.makedirs(OUT_DIR, exist_ok=True)

    # 1. documents + article counts (coverage tab)
    documents = read_table("marts.dim_document")
    articles = read_table("marts.fct_article")
    coverage = articles.groupby("document_key").size().rename("articles").reset_index()
    documents = documents.merge(coverage, on="document_key", how="left")
    documents["articles"] = documents["articles"].fillna(0).astype(int)
    documents.to_csv(f"{OUT_DIR}/documents.csv", index=False)

    # 2. versions (timeline tab) and relations (amendments tab)
    versions = read_table("marts.dim_document_version")
    relations = read_table("marts.bridge_document_relation")
    versions.to_csv(f"{OUT_DIR}/versions.csv", index=False)
    relations.to_csv(f"{OUT_DIR}/relations.csv", index=False)

    # 3. articles (AI assistant grounding)
    article_cols = [
        "document_key",
        "article_number",
        "article_number_norm",
        "article_text",
        "search_text",
        "word_count",
        "text_source",
    ]
    articles[article_cols].to_csv(f"{OUT_DIR}/articles.csv", index=False)

    # 4. text metrics (metrics tab)
    metrics = build_metrics_table(
        read_table("metrics_structure"),
        read_table("metrics_text"),
        read_table("metrics_terms"),
        documents,
    )
    metrics.to_csv(f"{OUT_DIR}/metrics.csv", index=False)

    print(
        f"Wrote documents={len(documents)}, versions={len(versions)}, "
        f"relations={len(relations)}, articles={len(articles)}, metrics={len(metrics)} to {OUT_DIR}"
    )


if __name__ == "__main__":
    run()