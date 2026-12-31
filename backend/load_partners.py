from comtrade import preview
from comtrade_gate import hold_ingest_lock, release_ingest_lock
from db import apply_schema, get_conn
from ingest import mark_slice, slice_recorded, upsert_obs

PREVIEW_CAP = 500
PARTNER_SLICES = [
    {"freq": "A", "period": "2025", "reporter": 842, "flow": "X"},
    {"freq": "A", "period": "2025", "reporter": 842, "flow": "M"},
    {"freq": "A", "period": "2025", "reporter": 156, "flow": "X"},
    {"freq": "A", "period": "2025", "reporter": 156, "flow": "M"},
    {"freq": "M", "period": "202611", "reporter": 757, "flow": "X"},
    {"freq": "M", "period": "202611", "reporter": 757, "flow": "M"},
]


def store_partner_slice(conn, spec: dict) -> int:
    freq = spec["freq"]
    period = spec["period"]
    reporter = spec["reporter"]
    flow = spec["flow"]
    slice_key = f"partners_{reporter}_{flow}"
    if slice_recorded(conn, freq, period, slice_key):
        print(f"{freq} {period} {slice_key}: skip stored slice")
        row = conn.execute(
            """
            SELECT row_count FROM slice_index
            WHERE freq = %s AND period = %s AND slice_key = %s
            """,
            (freq, period, slice_key),
        ).fetchone()
        return row["row_count"] if row else 0
    rows = preview(
        freq,
        reporterCode=reporter,
        period=period,
        cmdCode="TOTAL",
        flowCode=flow,
        customsCode="C00",
        motCode=0,
        partner2Code=0,
    )
    partner_rows = [row for row in rows if str(row.get("partnerCode")) not in {"", "0"}]
    stored = upsert_obs(conn, partner_rows)
    mark_slice(conn, freq, period, slice_key, stored, truncated=len(rows) >= PREVIEW_CAP)
    conn.commit()
    print(f"{freq} {period} {slice_key}: {stored}")
    return stored


def main() -> None:
    apply_schema()
    lock_conn = hold_ingest_lock()
    try:
        with get_conn() as conn:
            for spec in PARTNER_SLICES:
                store_partner_slice(conn, spec)
        print("partner slice load complete")
    finally:
        release_ingest_lock(lock_conn)


if __name__ == "__main__":
    main()
