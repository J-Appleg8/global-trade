import argparse

from comtrade import MissingApiKey, api_key_present, availability, iter_keyed_csv
from comtrade_gate import hold_ingest_lock, release_ingest_lock
from db import apply_schema, get_conn
from ingest import (
    VOLUME_HS6,
    load_references,
    mark_slice,
    slice_recorded,
    upsert_obs,
)

USA = 842
CHINA = 156
BATCH = 500
BOUNDED_PERIODS = [
    {
        "kind": "prior_year",
        "freq": "A",
        "period": "2025",
        "label": "Prior year (2025)",
    },
    {
        "kind": "prior_month",
        "freq": "M",
        "period": "202509",
        "label": "September 2025",
    },
]


def require_key() -> None:
    if not api_key_present():
        raise MissingApiKey("COMTRADE_API_KEY is missing")


def store_availability(conn, spec: dict, refresh: bool = False) -> list[int]:
    freq = spec["freq"]
    period = spec["period"]
    stored = conn.execute(
        "SELECT reporter_count FROM periods WHERE kind = %s AND freq = %s AND period = %s",
        (spec["kind"], freq, period),
    ).fetchone()
    if stored and not refresh:
        print(f"availability {freq} {period}: skip stored period")
        rows = conn.execute(
            """
            SELECT DISTINCT reporter_code
            FROM trade_obs
            WHERE freq = %s AND period = %s AND partner_code = 0 AND cmd_code = 'TOTAL'
            ORDER BY reporter_code
            """,
            (freq, period),
        ).fetchall()
        return [row["reporter_code"] for row in rows]
    reporters = availability(freq, period)
    reporter_codes = sorted({int(row["reporterCode"]) for row in reporters})
    conn.execute(
        """
        INSERT INTO periods (kind, freq, period, label, reporter_count)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (kind) DO UPDATE SET
          freq = EXCLUDED.freq,
          period = EXCLUDED.period,
          label = EXCLUDED.label,
          reporter_count = EXCLUDED.reporter_count
        """,
        (spec["kind"], freq, period, spec["label"], len(reporter_codes)),
    )
    print(f"availability {freq} {period}: {len(reporter_codes)} reporters")
    return reporter_codes


def store_keyed_slice(conn, freq: str, period: str, slice_key: str, refresh: bool, **params) -> int:
    if not refresh and slice_recorded(conn, freq, period, slice_key):
        print(f"  {slice_key}: skip stored slice")
        row = conn.execute(
            """
            SELECT row_count FROM slice_index
            WHERE freq = %s AND period = %s AND slice_key = %s
            """,
            (freq, period, slice_key),
        ).fetchone()
        return row["row_count"] if row else 0
    stored = 0
    batch: list[dict] = []
    for row in iter_keyed_csv(freq, period=period, **params):
        batch.append(row)
        if len(batch) >= BATCH:
            stored += upsert_obs(conn, batch)
            batch = []
    if batch:
        stored += upsert_obs(conn, batch)
    mark_slice(conn, freq, period, slice_key, stored)
    print(f"  {slice_key}: {stored}")
    return stored


def load_period(conn, spec: dict, refresh: bool = False) -> None:
    freq = spec["freq"]
    period = spec["period"]
    print(f"bounded load {spec['kind']} {freq} {period}")
    store_availability(conn, spec, refresh=refresh)
    for flow in ("X", "M"):
        store_keyed_slice(
            conn,
            freq,
            period,
            f"total_world_{flow}",
            refresh,
            cmdCode="TOTAL",
            flowCode=flow,
            partnerCode=0,
        )
        store_keyed_slice(
            conn,
            freq,
            period,
            f"ag2_world_{flow}",
            refresh,
            cmdCode="AG2",
            flowCode=flow,
            partnerCode=0,
        )
    if freq == "A" and period == "2025":
        for reporter in (USA, CHINA):
            for flow in ("X", "M"):
                store_keyed_slice(
                    conn,
                    freq,
                    period,
                    f"partners_{reporter}_{flow}",
                    refresh,
                    reporterCode=reporter,
                    cmdCode="TOTAL",
                    flowCode=flow,
                )
    for code in VOLUME_HS6:
        store_keyed_slice(
            conn,
            freq,
            period,
            f"volume_{code}",
            refresh,
            cmdCode=code,
            flowCode="X",
            partnerCode=0,
        )


def planned_slices() -> list[str]:
    keys = []
    for spec in BOUNDED_PERIODS:
        for flow in ("X", "M"):
            keys.append(f"{spec['freq']}:{spec['period']}:total_world_{flow}")
            keys.append(f"{spec['freq']}:{spec['period']}:ag2_world_{flow}")
        if spec["freq"] == "A":
            for reporter in (USA, CHINA):
                for flow in ("X", "M"):
                    keys.append(f"{spec['freq']}:{spec['period']}:partners_{reporter}_{flow}")
        for code in VOLUME_HS6:
            keys.append(f"{spec['freq']}:{spec['period']}:volume_{code}")
    return keys


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    require_key()
    apply_schema()
    lock_conn = hold_ingest_lock()
    try:
        with get_conn() as conn:
            load_references(conn, refresh=args.refresh)
        for spec in BOUNDED_PERIODS:
            with get_conn() as conn:
                load_period(conn, spec, refresh=args.refresh)
        print("bounded load complete")
    finally:
        release_ingest_lock(lock_conn)


if __name__ == "__main__":
    main()
