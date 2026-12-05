import os

import pandas as pd
from sqlalchemy import create_engine

# Local runs fall back to SQLite; inside Docker DATABASE_URL points to PostgreSQL.
DB_URL = os.getenv("DATABASE_URL", "sqlite:///local_laws.db")
engine = create_engine(DB_URL)


def read_table(table_name: str, query: str = None) -> pd.DataFrame:
    sql = query if query else f"SELECT * FROM {table_name}"
    return pd.read_sql(sql, con=engine)


def read_corpus() -> pd.DataFrame:
    """The one article corpus: the warehouse fact table, not the raw table.

    Returns the columns the metrics modules already expect
    (law_number, year, article_number, article_content, word_count), so each
    module changes one line instead of its logic.
    """
    return read_table(
        "marts.fct_article",
        """
        select split_part(document_key, '/', 1)::int as law_number,
               split_part(document_key, '/', 2)::int as year,
               article_number,
               article_number_norm,
               article_text as article_content,
               word_count,
               text_source
        from marts.fct_article
        """,
    )


def write_table(df: pd.DataFrame, table_name: str, if_exists: str = "replace") -> None:
    df.to_sql(table_name, con=engine, if_exists=if_exists, index=False)