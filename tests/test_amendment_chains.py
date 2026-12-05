import json
from datetime import date
from pathlib import Path

SEED = Path(__file__).resolve().parents[1] / "data" / "seed" / "amendment_chains.json"

PREFIX = {"law": "law", "regulation": "reg"}
ROLES = {"base_law", "base_regulation", "amendment", "regulation_amendment"}


def load():
    return json.loads(SEED.read_text(encoding="utf-8-sig"))


def test_seed_counts():
    seed = load()
    assert len(seed["documents"]) == 9
    assert len(seed["relations"]) == 8


def test_doc_ids_unique():
    ids = [d["doc_id"] for d in load()["documents"]]
    assert len(ids) == len(set(ids))


def test_doc_id_matches_number_and_year():
    for d in load()["documents"]:
        assert d["doc_id"] == f"{PREFIX[d['doc_type']]}_{d['doc_number']}_{d['doc_year']}"


def test_natural_keys_unique():
    keys = [(d["doc_number"], d["doc_year"]) for d in load()["documents"]]
    assert len(keys) == len(set(keys))


def test_roles_known():
    roles = {d["role"] for d in load()["documents"]}
    assert roles <= ROLES


def test_dates_iso_or_null():
    for d in load()["documents"]:
        for field in ("issued_on", "effective_on"):
            if d[field] is not None:
                date.fromisoformat(d[field])


def test_effective_not_before_issue():
    for d in load()["documents"]:
        if d["issued_on"] and d["effective_on"]:
            assert d["effective_on"] >= d["issued_on"], d["doc_id"]


def test_relations_reference_existing_documents():
    ids = {d["doc_id"] for d in load()["documents"]}
    for r in load()["relations"]:
        assert r["source_doc_id"] in ids
        assert r["target_doc_id"] in ids


def test_no_duplicate_edges():
    edges = {(r["source_doc_id"], r["target_doc_id"], r["relation_type"])
             for r in load()["relations"]}
    assert len(edges) == len(load()["relations"])


def test_no_self_edges():
    for r in load()["relations"]:
        assert r["source_doc_id"] != r["target_doc_id"]


def test_missing_text_is_explained():
    for d in load()["documents"]:
        assert isinstance(d["text_available"], bool)
        if not d["text_available"]:
            assert d["text_source"], d["doc_id"]