import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://trade:trade@127.0.0.1:5432/global_trade",
)


def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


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


def apply_schema():
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    with open(schema_path, encoding="utf-8") as fh:
        sql = fh.read()
    with get_conn() as conn:
        conn.execute(sql)
