from pathlib import Path

import pandas as pd

from dashboard.rag import build_system_prompt, normalize_query, retrieve_context


def _write_sample_data(data_dir: Path, include_articles: bool = True) -> None:
    pd.DataFrame(
        [
            {
                "document_key": "3/2005",
                "title_ar": "قانون حماية المنافسة ومنع الممارسات الاحتكارية",
                "doc_type": "law",
                "in_chain": True,
                "text_available": False,
                "articles": 0,
            },
            {
                "document_key": "14/2025",
                "title_ar": "قانون العمل الجديد رقم 14 لسنة 2025",
                "doc_type": "law",
                "in_chain": False,
                "text_available": True,
                "articles": 2,
            },
        ]
    ).to_csv(data_dir / "documents.csv", index=False)

    pd.DataFrame(
        [
            {
                "base_document_key": "3/2005",
                "version_doc_id": "law_56_2014",
                "version_document_key": "56/2014",
                "version_no": 4,
                "date_status": "known",
                "end_status": "closed",
                "valid_from": "2014-07-03",
                "valid_to": "2019-04-09",
                "is_current": False,
            }
        ]
    ).to_csv(data_dir / "versions.csv", index=False)

    pd.DataFrame(
        [
            {
                "source_document_key": "56/2014",
                "target_document_key": "3/2005",
                "relation_type": "amends",
                "is_derived": False,
                "evidence": "تعديل بعض أحكام قانون حماية المنافسة",
            }
        ]
    ).to_csv(data_dir / "relations.csv", index=False)

    if include_articles:
        pd.DataFrame(
            [
                {
                    "document_key": "14/2025",
                    "article_number": "1",
                    "article_number_norm": "1",
                    "article_text": "يعمل باحكام قانون العمل المرافق في شان العاملين بالقطاع الخاص.",
                    "search_text": "يعمل باحكام قانون العمل المرافق في شان العاملين بالقطاع الخاص.",
                    "word_count": 10,
                    "text_source": "corpus",
                },
                {
                    "document_key": "14/2025",
                    "article_number": "143",
                    "article_number_norm": "143",
                    "article_text": "لا يجوز توقيع جزاء الخصم على العامل لاكثر من خمسة ايام.",
                    "search_text": "لا يجوز توقيع جزاء الخصم على العامل لاكثر من خمسة ايام.",
                    "word_count": 11,
                    "text_source": "corpus",
                },
            ]
        ).to_csv(data_dir / "articles.csv", index=False)


def test_normalize_query_handles_arabic_and_digits():
    assert normalize_query("المادة ١٤٣ أُولى") == "الماده 143 اولي"


def test_retrieve_context_matches_document_and_article(tmp_path: Path):
    _write_sample_data(tmp_path, include_articles=True)
    res = retrieve_context("ما هي عقوبة الخصم في المادة 143 من 14/2025؟", tmp_path)

    assert res.has_articles is True
    assert "14/2025" in res.context
    assert "مادة 143" in res.context
    assert any(s["key"] == "14/2025 مادة 143" for s in res.sources)


def test_retrieve_context_includes_versions_and_missing_text_flag(tmp_path: Path):
    _write_sample_data(tmp_path, include_articles=False)
    res = retrieve_context("Which version of 3/2005 was in force in 2016?", tmp_path)

    assert res.has_articles is False
    assert "text_available=False" in res.context
    assert "law_56_2014" in res.context
    assert "amends" in res.context


def test_build_system_prompt_mentions_grounding_rules():
    prompt = build_system_prompt("sample context")
    assert "sample context" in prompt
    assert "text_available=False" in prompt
