import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is missing")
    return url
BACKEND_DIR = os.path.dirname(__file__)
MIGRATIONS = (
    (1, os.path.join(BACKEND_DIR, "schema.sql")),
    (2, os.path.join(BACKEND_DIR, "migrations", "002_period_catalog.sql")),
    (3, os.path.join(BACKEND_DIR, "migrations", "003_classification_code.sql")),
    (4, os.path.join(BACKEND_DIR, "migrations", "004_period_links_numeric_indexes.sql")),
    (5, os.path.join(BACKEND_DIR, "migrations", "005_reference_checks_and_summaries.sql")),
)


def connect():
    return psycopg.connect(database_url(), row_factory=dict_row)


@contextmanager
def get_conn():
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _read_sql(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def apply_schema():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              version INTEGER PRIMARY KEY,
              applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        applied = {
            row["version"]
            for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
        }
        for version, path in MIGRATIONS:
            if version in applied:
                continue
            conn.execute(_read_sql(path))
            conn.execute(
                "INSERT INTO schema_migrations (version) VALUES (%s)",
                (version,),
            )
