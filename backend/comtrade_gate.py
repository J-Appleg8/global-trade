import threading
import time
from datetime import date

from db import connect

GATE_LOCK = 87420105
INGEST_LOCK = 87420106
MIN_INTERVAL_SECONDS = 1.05
DAILY_CAP = 500

_held = threading.local()


class BudgetExceeded(RuntimeError):
    pass


class IngestBusy(RuntimeError):
    pass


def _utc_today(conn) -> date:
    row = conn.execute("SELECT (NOW() AT TIME ZONE 'UTC')::date AS day").fetchone()
    return row["day"]


def acquire_call_slot() -> None:
    if getattr(_held, "conn", None) is not None:
        raise RuntimeError("Comtrade gate slot already held on this thread")
    conn = connect()
    try:
        conn.execute("SELECT pg_advisory_lock(%s)", (GATE_LOCK,))
        row = conn.execute(
            "SELECT last_call_at, day, call_count FROM comtrade_gate WHERE id = 1 FOR UPDATE"
        ).fetchone()
        today = _utc_today(conn)
        count = 0 if row["day"] != today else row["call_count"]
        if count >= DAILY_CAP:
            conn.rollback()
            conn.execute("SELECT pg_advisory_unlock(%s)", (GATE_LOCK,))
            conn.commit()
            conn.close()
            raise BudgetExceeded(
                f"UN Comtrade daily budget of {DAILY_CAP} calls is spent"
            )
        if row["last_call_at"] is not None:
            wait_row = conn.execute(
                """
                SELECT GREATEST(
                  0,
                  %s - EXTRACT(EPOCH FROM (NOW() - %s))
                ) AS wait_seconds
                """,
                (MIN_INTERVAL_SECONDS, row["last_call_at"]),
            ).fetchone()
            wait_seconds = float(wait_row["wait_seconds"] or 0)
            if wait_seconds > 0:
                time.sleep(wait_seconds)
        conn.execute(
            """
            UPDATE comtrade_gate
            SET last_call_at = NOW(), day = %s, call_count = %s
            WHERE id = 1
            """,
            (today, count + 1),
        )
        conn.commit()
        _held.conn = conn
    except BudgetExceeded:
        raise
    except Exception:
        try:
            conn.execute("SELECT pg_advisory_unlock(%s)", (GATE_LOCK,))
            conn.commit()
        except Exception:
            pass
        conn.close()
        raise


def release_call_slot() -> None:
    conn = getattr(_held, "conn", None)
    if conn is None:
        return
    try:
        conn.execute("SELECT pg_advisory_unlock(%s)", (GATE_LOCK,))
        conn.commit()
    finally:
        conn.close()
        _held.conn = None


def ingest_lock_held() -> bool:
    conn = connect()
    try:
        row = conn.execute(
            """
            SELECT EXISTS (
              SELECT 1
              FROM pg_locks
              WHERE locktype = 'advisory'
                AND granted
                AND classid = 0
                AND objid = %s
                AND objsubid = 1
            ) AS held
            """,
            (INGEST_LOCK,),
        ).fetchone()
        conn.commit()
        return bool(row["held"])
    finally:
        conn.close()


def hold_ingest_lock():
    conn = connect()
    row = conn.execute("SELECT pg_try_advisory_lock(%s) AS locked", (INGEST_LOCK,)).fetchone()
    conn.commit()
    if not row["locked"]:
        conn.close()
        raise IngestBusy("Another ingest is already running")
    return conn


def release_ingest_lock(conn) -> None:
    try:
        conn.execute("SELECT pg_advisory_unlock(%s)", (INGEST_LOCK,))
        conn.commit()
    finally:
        conn.close()
