import psycopg
import pytest

from db import apply_schema, connect, get_conn


CONSTRAINTS = {
    "trade_obs_freq_check",
    "trade_obs_flow_code_check",
    "trade_obs_partner_code_check",
    "trade_obs_reporter_fk",
    "trade_obs_partner_fk",
    "trade_obs_cmd_fk",
    "trade_obs_period_fk",
    "trade_obs_period_format_check",
}


def constraint_names(conn):
    rows = conn.execute(
        """
        SELECT conname
        FROM pg_constraint
        WHERE conrelid = 'trade_obs'::regclass
        """
    ).fetchall()
    return {row["conname"] for row in rows}


def test_apply_schema_adds_constraints_without_dropping_rows():
    apply_schema()
    with get_conn() as conn:
        before = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()["n"]
        names = constraint_names(conn)
        versions = [
            row["version"]
            for row in conn.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        ]
        period_pk = conn.execute(
            """
            SELECT a.attname
            FROM pg_index i
            JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
            WHERE i.indrelid = 'periods'::regclass AND i.indisprimary
            ORDER BY a.attnum
            """
        ).fetchall()
        classification = conn.execute(
            """
            SELECT is_nullable
            FROM information_schema.columns
            WHERE table_name = 'trade_obs' AND column_name = 'classification_code'
            """
        ).fetchone()
    apply_schema()
    with get_conn() as conn:
        after = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()["n"]
        again = constraint_names(conn)
    assert CONSTRAINTS <= names
    assert CONSTRAINTS <= again
    assert versions == [1, 2, 3, 4, 5]
    with get_conn() as conn:
        value_type = conn.execute(
            """
            SELECT data_type
            FROM information_schema.columns
            WHERE table_name = 'trade_obs' AND column_name = 'primary_value'
            """
        ).fetchone()
        cmd_index = conn.execute(
            """
            SELECT 1 FROM pg_indexes
            WHERE tablename = 'trade_obs' AND indexname = 'trade_obs_cmd_idx'
            """
        ).fetchone()
        slice_fk = conn.execute(
            """
            SELECT 1 FROM pg_constraint
            WHERE conname = 'slice_index_period_fk'
            """
        ).fetchone()
    assert value_type["data_type"] == "numeric"
    assert cmd_index
    assert slice_fk
    assert [row["attname"] for row in period_pk] == ["freq", "period"]
    assert classification["is_nullable"] == "YES"
    assert after == before


def reject(sql: str, error):
    conn = connect()
    try:
        with pytest.raises(error):
            conn.execute(sql)
        conn.rollback()
    finally:
        conn.close()


def test_trade_obs_rejects_invalid_codes():
    apply_schema()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO countries (code, name, is_group)
            VALUES (0, 'World', TRUE)
            ON CONFLICT (code) DO NOTHING
            """
        )
        conn.execute(
            """
            INSERT INTO hs_codes (code, name, aggr_level)
            VALUES ('TOTAL', 'Total', 0)
            ON CONFLICT (code) DO NOTHING
            """
        )
        conn.execute(
            """
            INSERT INTO countries (code, name, is_group)
            VALUES (999101, 'Schema test', FALSE)
            ON CONFLICT (code) DO NOTHING
            """
        )
        conn.execute(
            """
            INSERT INTO periods (freq, period, label, reporter_count)
            VALUES ('A', '2096', 'Year 2096', 0)
            ON CONFLICT (freq, period) DO NOTHING
            """
        )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('Q', '2096', 999101, 0, 'X', 'TOTAL', 1)
        """,
        psycopg.errors.CheckViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '2096', 999101, 0, 'Z', 'TOTAL', 1)
        """,
        psycopg.errors.CheckViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '2096', 999101, -1, 'X', 'TOTAL', 1)
        """,
        psycopg.errors.CheckViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '2096', 999102, 0, 'X', 'TOTAL', 1)
        """,
        psycopg.errors.ForeignKeyViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '2096', 999101, 0, 'X', 'NOPE', 1)
        """,
        psycopg.errors.ForeignKeyViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '20961', 999101, 0, 'X', 'TOTAL', 1)
        """,
        psycopg.errors.CheckViolation,
    )
    reject(
        """
        INSERT INTO trade_obs (
          freq, period, reporter_code, partner_code, flow_code, cmd_code, primary_value
        ) VALUES ('A', '2095', 999101, 0, 'X', 'TOTAL', 1)
        """,
        psycopg.errors.ForeignKeyViolation,
    )
    with get_conn() as conn:
        conn.execute("DELETE FROM trade_obs WHERE period IN ('2096', '2095', '20961')")
        conn.execute("DELETE FROM countries WHERE code = 999101")
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2096'")


def test_reference_tables_reject_illegal_levels_and_iso_lengths():
    apply_schema()
    reject(
        "INSERT INTO hs_codes (code, name, aggr_level) VALUES ('BAD_NEG', 'bad', -1)",
        psycopg.errors.CheckViolation,
    )
    reject(
        """
        INSERT INTO countries (code, iso2, iso3, name, is_group)
        VALUES (9001, 'TOOLONG_ISO2', 'WAYTOOLONG_ISO3', 'Bad Lengths', FALSE)
        """,
        psycopg.errors.CheckViolation,
    )
