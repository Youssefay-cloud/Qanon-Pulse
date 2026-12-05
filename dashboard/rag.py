"""Lightweight retrieval over exported Qanun Pulse warehouse CSVs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

_DIACRITICS = re.compile(r"[\u064B-\u0652\u0670\u0640]")
_CHAR_MAP = {
    "\u06cc": "\u064a",  # Persian yeh -> Arabic yeh
    "\u06a9": "\u0643",  # Persian kaf -> Arabic kaf
    "\u0623": "\u0627",  # Alef with hamza above -> alef
    "\u0622": "\u0627",  # Alef with madda -> alef
    "\u0625": "\u0627",  # Alef with hamza below -> alef
    "\u0629": "\u0647",  # Teh marbuta -> heh (helps keyword matching)
    "\u0649": "\u064a",  # Alef maksura -> yeh (helps keyword matching)
}
for _i in range(10):
    _CHAR_MAP[chr(0x0660 + _i)] = str(_i)
    _CHAR_MAP[chr(0x06F0 + _i)] = str(_i)
_CHAR_TABLE = str.maketrans(_CHAR_MAP)

_DOC_KEY_RE = re.compile(r"\b(\d{1,5})\s*/\s*(\d{4})\b")
_WORD_RE = re.compile(r"[\w\u0600-\u06FF]+")
_STOPWORDS = {
    "في", "من", "على", "الى", "عن", "مع", "هذا", "هذه", "التي", "الذي",
    "ما", "هو", "هي", "او", "و", "ان", "لا", "كل", "تم", "كان", "بين",
    "the", "is", "are", "was", "were", "what", "which", "who", "how",
    "when", "where", "in", "on", "of", "to", "for", "and", "or", "a", "an",
    "law", "laws", "article", "articles", "قانون", "مادة", "المادة", "لسنة",
}


@dataclass
class RetrievalResult:
    context: str
    sources: list[dict[str, str]]
    has_articles: bool


def normalize_query(text: str) -> str:
    """Normalize Arabic variants, digits, and whitespace for search matching."""
    if not isinstance(text, str):
        return ""
    cleaned = _DIACRITICS.sub("", text.translate(_CHAR_TABLE).lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _tokenize(text: str) -> set[str]:
    norm = normalize_query(text)
    tokens = set(_WORD_RE.findall(norm))
    return {t for t in tokens if len(t) >= 2 and t not in _STOPWORDS}


def _extract_doc_keys(query: str) -> set[str]:
    norm = normalize_query(query)
    return {f"{num}/{year}" for num, year in _DOC_KEY_RE.findall(norm)}


def _truncate(text: str, limit: int = 650) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _score_text(haystack: str, tokens: set[str]) -> int:
    if not haystack or not tokens:
        return 0
    norm = normalize_query(haystack)
    return sum(2 if f" {t} " in f" {norm} " else 1 for t in tokens if t in norm)


def _select_documents(
    docs: pd.DataFrame,
    query: str,
    tokens: set[str],
    explicit_keys: set[str],
    doc_filter: str | None,
    limit: int = 6,
) -> pd.DataFrame:
    if doc_filter and doc_filter != "All":
        return docs[docs["document_key"] == doc_filter].copy()

    scored = docs.copy()
    scored["_score"] = scored.apply(
        lambda r: (
            (10 if r["document_key"] in explicit_keys else 0)
            + _score_text(f"{r['document_key']} {r.get('title_ar', '')} {r.get('doc_type', '')}", tokens)
        ),
        axis=1,
    )
    matched = scored[scored["_score"] > 0].sort_values(
        ["_score", "in_chain", "articles"], ascending=[False, False, False]
    )
    if matched.empty:
        # Fall back to chain documents and largest corpus laws so overview questions work.
        matched = scored.sort_values(["in_chain", "articles"], ascending=[False, False])
    return matched.head(limit)


def _select_articles(
    articles: pd.DataFrame,
    tokens: set[str],
    explicit_keys: set[str],
    target_doc_keys: set[str],
    doc_filter: str | None,
    limit: int = 5,
) -> pd.DataFrame:
    if articles.empty:
        return articles

    pool = articles
    if doc_filter and doc_filter != "All":
        pool = pool[pool["document_key"] == doc_filter]
    if pool.empty:
        return pool

    scored = pool.copy()
    search_col = "search_text" if "search_text" in scored.columns else "article_text"

    def score_row(row: pd.Series) -> int:
        s = 0
        if row["document_key"] in explicit_keys:
            s += 8
        elif row["document_key"] in target_doc_keys:
            s += 2
        art_num = normalize_query(str(row.get("article_number", "")))
        art_norm = normalize_query(str(row.get("article_number_norm", "")))
        if art_num in tokens or art_norm in tokens:
            s += 10
        s += _score_text(str(row.get(search_col, "")), tokens) * 2
        return s

    scored["_score"] = scored.apply(score_row, axis=1)
    hits = scored[scored["_score"] > 0].sort_values(["_score", "word_count"], ascending=[False, True])
    if hits.empty and doc_filter and doc_filter != "All":
        hits = scored.head(limit)
    return hits.head(limit)


def retrieve_context(
    query: str,
    data_dir: Path,
    doc_filter: str | None = None,
    max_articles: int = 5,
) -> RetrievalResult:
    """Build a compact warehouse context block and source list for the LLM."""
    docs = pd.read_csv(data_dir / "documents.csv")
    versions = pd.read_csv(data_dir / "versions.csv")
    relations = pd.read_csv(data_dir / "relations.csv")

    articles_path = data_dir / "articles.csv"
    has_articles = articles_path.exists()
    articles = pd.read_csv(articles_path) if has_articles else pd.DataFrame()

    tokens = _tokenize(query)
    explicit_keys = _extract_doc_keys(query)

    selected_docs = _select_documents(docs, query, tokens, explicit_keys, doc_filter)
    target_keys = set(selected_docs["document_key"].tolist()) | explicit_keys
    if doc_filter and doc_filter != "All":
        target_keys = {doc_filter}

    lines = [
        f"Warehouse summary: {len(docs)} documents known, "
        f"{int(docs['text_available'].fillna(False).sum())} with usable text, "
        f"{int(docs['articles'].fillna(0).sum())} articles total, "
        f"{len(versions)} version windows, {len(relations)} relations."
    ]

    sources: list[dict[str, str]] = []
    if not selected_docs.empty:
        lines.append("\nRelevant documents:")
        for _, r in selected_docs.iterrows():
            lines.append(
                f"- {r['document_key']} ({r.get('doc_type', 'unknown')}): "
                f"{r.get('title_ar', 'missing title')} | "
                f"text_available={bool(r.get('text_available', False))}, "
                f"articles={int(r.get('articles', 0))}, in_chain={bool(r.get('in_chain', False))}"
            )
            sources.append(
                {
                    "type": "document",
                    "key": str(r["document_key"]),
                    "label": str(r.get("title_ar", r["document_key"])),
                }
            )

    rel_versions = versions[
        versions["base_document_key"].isin(target_keys)
        | versions["version_document_key"].isin(target_keys)
    ]
    if not rel_versions.empty:
        lines.append("\nVersion timeline windows:")
        for _, v in rel_versions.head(10).iterrows():
            lines.append(
                f"- chain={v['base_document_key']} v{int(v['version_no'])} "
                f"({v['version_document_key']} / {v['version_doc_id']}): "
                f"valid_from={v['valid_from']}, valid_to={v['valid_to']}, "
                f"date_status={v['date_status']}, end_status={v['end_status']}, "
                f"is_current={bool(v['is_current'])}"
            )

    rel_edges = relations[
        relations["source_document_key"].isin(target_keys)
        | relations["target_document_key"].isin(target_keys)
    ]
    if not rel_edges.empty:
        lines.append("\nDocument relations:")
        for _, e in rel_edges.head(10).iterrows():
            lines.append(
                f"- {e['source_document_key']} --[{e['relation_type']}]--> "
                f"{e['target_document_key']} (evidence: {_truncate(e.get('evidence', ''), 160)})"
            )

    selected_articles = _select_articles(
        articles, tokens, explicit_keys, target_keys, doc_filter, limit=max_articles
    )
    if not selected_articles.empty:
        lines.append("\nMatching article excerpts:")
        for _, a in selected_articles.iterrows():
            doc_key = str(a["document_key"])
            art_num = str(a["article_number"])
            lines.append(f"[{doc_key} | مادة {art_num}]: {_truncate(a['article_text'], 650)}")
            sources.append(
                {
                    "type": "article",
                    "key": f"{doc_key} مادة {art_num}",
                    "label": _truncate(a["article_text"], 120),
                }
            )

    return RetrievalResult(
        context="\n".join(lines),
        sources=sources,
        has_articles=has_articles,
    )


def build_system_prompt(context: str) -> str:
    """Create a grounded system prompt for the Qanun Pulse assistant."""
    return (
        "You are Qanun Pulse AI, an assistant for an Egyptian legislation data warehouse.\n"
        "Answer in the same language as CSVsthe user's question (Arabic or English).\n"
        "Use ONLY the provided warehouse context below to make factual claims about laws, "
        "articles, effective dates, versions, and amendments.\n"
        "If a document has text_available=False or 0 articles, state clearly that its text "
        "is missing/unreadable in the warehouse instead of guessing its contents.\n"
        "Cite document keys (e.g., 14/2025 or 3/2005) and article numbers when available. "
        "This is informational only, not legal advice.\n\n"
        f"--- WAREHOUSE CONTEXT ---\n{context}\n--- END CONTEXT ---"
    )
