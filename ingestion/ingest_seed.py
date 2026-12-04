import json
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB

SEED_DIR = Path(os.getenv("SEED_DIR", "data/seed"))
engine = create_engine(os.environ["DATABASE_URL"])


def read_jsonl(path):
    """Read a .jsonl file, skipping junk lines (e.g. the 'Warning: truncated...' header)."""
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("{"):
            rows.append(json.loads(line))
    return rows


def jsonb_columns(df):
    """Columns that hold lists/dicts must be stored as JSONB."""
    return {
        c: JSONB
        for c in df.columns
        if df[c].map(lambda v: isinstance(v, (list, dict))).any()
    }


def load(df, table):
    df.to_sql(table, engine, if_exists="replace", index=False, dtype=jsonb_columns(df))
    print(f"{table}: {len(df)} rows")


# 1) seed records: one row per record, full JSON kept in `payload`
records = read_jsonl(SEED_DIR / "egypt_citizen_law_seed.jsonl")
seed_df = pd.DataFrame(
    {
        "record_id": [r["record_id"] for r in records],
        "record_type": [r["record_type"] for r in records],
        "domain": [r.get("domain") for r in records],
        "payload": records,
    }
)
load(seed_df, "raw_seed_records")

# 2) law catalog
catalog = json.loads((SEED_DIR / "citizen_law_priority_catalog.json").read_text(encoding="utf-8-sig"))
load(pd.DataFrame(catalog["laws"]), "raw_law_catalog")

# 3) sources catalog
sources = json.loads((SEED_DIR / "legal_sources_catalog.json").read_text(encoding="utf-8-sig"))
load(pd.DataFrame(sources["sources"]), "raw_sources")

# 4) document version chains (SCD2 source): documents + relations
chains = json.loads(
    (SEED_DIR / "amendment_chains.json").read_text(encoding="utf-8-sig")
)
load(pd.DataFrame(chains["documents"]), "raw_document_versions")
load(pd.DataFrame(chains["relations"]), "raw_document_relations")