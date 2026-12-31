from comtrade import preview
from comtrade_gate import hold_ingest_lock, release_ingest_lock
from db import apply_schema, get_conn
from ingest import mark_slice, slice_recorded, upsert_obs

PREVIEW_CAP = 500


def missing_partner_slices(conn) -> list[dict]:
    rows = conn.execute(
        """
        SELECT DISTINCT t.freq, t.period, t.reporter_code
        FROM trade_obs t
        JOIN countries c ON c.code = t.reporter_code
        WHERE t.partner_code = 0
          AND t.cmd_code = 'TOTAL'
          AND c.is_group = FALSE
          AND NOT EXISTS (
            SELECT 1
            FROM trade_obs p
            WHERE p.freq = t.freq
              AND p.period = t.period
              AND p.reporter_code = t.reporter_code
              AND p.partner_code <> 0
              AND p.cmd_code = 'TOTAL'
          )
        ORDER BY t.freq, t.period, t.reporter_code
        """
    ).fetchall()
    specs = []
    for row in rows:
        for flow in ("X", "M"):
            specs.append(
                {
                    "freq": row["freq"],
                    "period": row["period"],
                    "reporter": row["reporter_code"],
                    "flow": flow,
                }
            )
    return specs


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
            specs = missing_partner_slices(conn)
            print(f"partner slices to load: {len(specs)}")
            for spec in specs:
                store_partner_slice(conn, spec)
        print("partner slice load complete")
    finally:
        release_ingest_lock(lock_conn)


if __name__ == "__main__":
    main()
