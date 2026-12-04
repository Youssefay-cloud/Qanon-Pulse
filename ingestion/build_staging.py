"""Rebuild the staging views by applying the SQL files in sql/.

Runs after split_articles, inside the Airflow container.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
engine = create_engine(os.environ["DATABASE_URL"])

FILES = ["02_seed_articles.sql", "03_articles_unified.sql"]


def apply(path: Path) -> None:
    raw = engine.raw_connection()
    try:
        with raw.cursor() as cur:
            cur.execute(path.read_text(encoding="utf-8"))
        raw.commit()
    finally:
        raw.close()
    print(f"applied {path.name}")


if __name__ == "__main__":
    for name in FILES:
        apply(SQL_DIR / name)
    print("staging views rebuilt")