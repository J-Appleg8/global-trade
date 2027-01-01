import argparse

from comtrade import KEYED_PAGE_SIZE, MissingApiKey, api_key_present, availability, iter_keyed_csv
from comtrade_gate import hold_ingest_lock, release_ingest_lock
from db import apply_schema, get_conn
from ingest import (
    VOLUME_HS6,
    chapter_codes,
    load_references,
    mark_slice,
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
        "label": "Year 2025",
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
        "SELECT reporter_count FROM periods WHERE freq = %s AND period = %s",
        (freq, period),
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
        INSERT INTO periods (freq, period, label, reporter_count)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (freq, period) DO UPDATE SET
          label = EXCLUDED.label,
          reporter_count = EXCLUDED.reporter_count
        """,
        (freq, period, spec["label"], len(reporter_codes)),
    )
    conn.commit()
    print(f"availability {freq} {period}: {len(reporter_codes)} reporters")
    return reporter_codes


def slice_status(conn, freq: str, period: str, slice_key: str) -> dict | None:
    return conn.execute(
        """
        SELECT row_count, truncated FROM slice_index
        WHERE freq = %s AND period = %s AND slice_key = %s
        """,
        (freq, period, slice_key),
    ).fetchone()


def drop_world_partner(row: dict) -> bool:
    return str(row.get("partnerCode") or "") in {"", "0"}


def store_stream(conn, freq: str, drop_world: bool = False, **params) -> tuple[int, bool]:
    stored = 0
    counter: dict[str, int] = {}
    batch: list[dict] = []
    for row in iter_keyed_csv(freq, counter=counter, **params):
        if drop_world and drop_world_partner(row):
            continue
        batch.append(row)
        if len(batch) >= BATCH:
            stored += upsert_obs(conn, batch)
            conn.commit()
            batch = []
    if batch:
        stored += upsert_obs(conn, batch)
        conn.commit()
    return stored, counter.get("raw", 0) >= KEYED_PAGE_SIZE


def store_keyed_slice(
    conn,
    freq: str,
    period: str,
    slice_key: str,
    refresh: bool,
    reporter_codes: list[int] | None = None,
    chapters: list[str] | None = None,
    **params,
) -> int:
    existing = slice_status(conn, freq, period, slice_key)
    if existing and not refresh and not existing["truncated"]:
        print(f"  {slice_key}: skip stored slice")
        return existing["row_count"]
    drop_world = slice_key.startswith("partners_")
    stored, full = store_stream(conn, freq, drop_world=drop_world, period=period, **params)
    truncated = full
    if full and "reporterCode" not in params and reporter_codes:
        stored = 0
        truncated = False
        for reporter in reporter_codes:
            added, reporter_full = store_stream(
                conn,
                freq,
                drop_world=drop_world,
                period=period,
                reporterCode=reporter,
                **params,
            )
            stored += added
            if reporter_full and params.get("cmdCode") == "AG2" and chapters:
                for chapter in chapters:
                    added, chapter_full = store_stream(
                        conn,
                        freq,
                        drop_world=drop_world,
                        period=period,
                        reporterCode=reporter,
                        cmdCode=chapter,
                        **{key: value for key, value in params.items() if key != "cmdCode"},
                    )
                    stored += added
                    truncated = truncated or chapter_full
            else:
                truncated = truncated or reporter_full
    elif full and params.get("cmdCode") == "AG2" and chapters:
        stored = 0
        truncated = False
        for chapter in chapters:
            added, chapter_full = store_stream(
                conn,
                freq,
                drop_world=drop_world,
                period=period,
                cmdCode=chapter,
                **{key: value for key, value in params.items() if key != "cmdCode"},
            )
            stored += added
            truncated = truncated or chapter_full
    mark_slice(conn, freq, period, slice_key, stored, truncated=truncated)
    conn.commit()
    print(f"  {slice_key}: {stored} truncated={truncated}")
    return stored


def load_period(conn, spec: dict, refresh: bool = False) -> None:
    freq = spec["freq"]
    period = spec["period"]
    print(f"bounded load {spec['kind']} {freq} {period}")
    reporters = store_availability(conn, spec, refresh=refresh)
    chapters = chapter_codes(conn)
    for flow in ("X", "M"):
        store_keyed_slice(
            conn,
            freq,
            period,
            f"total_world_{flow}",
            refresh,
            reporter_codes=reporters,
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
            reporter_codes=reporters,
            chapters=chapters,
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
