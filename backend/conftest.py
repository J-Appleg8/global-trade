import os
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
TEST_DB = "global_trade_test"
COPY_TABLES = (
    "countries",
    "hs_codes",
    "periods",
    "trade_obs",
    "slice_index",
    "comtrade_gate",
    "stored_reporters",
    "stored_hs_codes",
)


def load_env() -> None:
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key, value)


def with_db(url: str, name: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(path=f"/{name}"))


def admin_url(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(path="/postgres"))


def ensure_test_database(live_url: str) -> str:
    test_url = with_db(live_url, TEST_DB)
    conn = psycopg.connect(admin_url(live_url), autocommit=True)
    try:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (TEST_DB,),
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        conn.close()
    return test_url


def copy_live_rows(live_url: str, test_url: str) -> None:
    live = psycopg.connect(live_url, row_factory=dict_row)
    test = psycopg.connect(test_url, row_factory=dict_row)
    try:
        live_count = live.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()["n"]
        test_count = test.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()["n"]
        if live_count == 0 or test_count > 0:
            return
        for table in COPY_TABLES:
            rows = live.execute(f"SELECT * FROM {table}").fetchall()
            test.execute(f"DELETE FROM {table}")
            if not rows:
                continue
            columns = list(rows[0].keys())
            placeholders = ", ".join(["%s"] * len(columns))
            col_sql = ", ".join(columns)
            with test.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})",
                    [tuple(row[col] for col in columns) for row in rows],
                )
        test.execute("DELETE FROM stored_reporters")
        test.execute(
            """
            INSERT INTO stored_reporters (reporter_code)
            SELECT DISTINCT reporter_code FROM trade_obs
            """
        )
        test.execute("DELETE FROM stored_hs_codes")
        test.execute(
            """
            INSERT INTO stored_hs_codes (cmd_code, row_count)
            SELECT cmd_code, COUNT(*)::integer
            FROM trade_obs
            WHERE cmd_code <> 'TOTAL'
            GROUP BY cmd_code
            """
        )
        test.commit()
    finally:
        live.close()
        test.close()


load_env()
LIVE_DATABASE_URL = os.environ.get("DATABASE_URL")
if not LIVE_DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing")
TEST_DATABASE_URL = ensure_test_database(LIVE_DATABASE_URL)

from db import apply_schema  # noqa: E402

os.environ["DATABASE_URL"] = LIVE_DATABASE_URL
apply_schema()
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
apply_schema()
copy_live_rows(LIVE_DATABASE_URL, TEST_DATABASE_URL)
