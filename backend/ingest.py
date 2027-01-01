import argparse
from datetime import date

from comtrade import HS_LIST, PARTNERS, REPORTERS, availability, get_json, parse_obs, preview
from comtrade_gate import hold_ingest_lock, release_ingest_lock
from db import apply_schema, get_conn

VOLUME_HS6 = [
    "270900",
    "271012",
    "271019",
    "270112",
    "260111",
    "260300",
    "100199",
    "100590",
    "120190",
    "271111",
]
VOLUME_BATCH = 3
PREVIEW_CAP = 500


def prior_periods(today: date | None = None) -> list[dict]:
    today = today or date.today()
    if today.month == 1:
        month_period = f"{today.year - 1}12"
        month_label = f"December {today.year - 1}"
    else:
        month_period = f"{today.year}{today.month - 1:02d}"
        month_label = date(today.year, today.month - 1, 1).strftime("%B %Y")
    year_period = str(today.year - 1)
    return [
        {
            "kind": "prior_month",
            "freq": "M",
            "period": month_period,
            "label": month_label,
        },
        {
            "kind": "prior_year",
            "freq": "A",
            "period": year_period,
            "label": f"Year {year_period}",
        },
    ]


def ensure_period(conn, freq: str, period: str) -> None:
    label = f"Year {period}" if freq == "A" else period
    conn.execute(
        """
        INSERT INTO periods (freq, period, label, reporter_count)
        VALUES (%s, %s, %s, 0)
        ON CONFLICT (freq, period) DO NOTHING
        """,
        (freq, period, label),
    )


def upsert_obs(conn, rows: list[dict]) -> int:
    parsed = [item for item in (parse_obs(row) for row in rows) if item]
    if not parsed:
        return 0
    for freq, period in {(item[0], item[1]) for item in parsed}:
        ensure_period(conn, freq, period)
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO trade_obs (
              freq, period, reporter_code, partner_code, flow_code, cmd_code,
              primary_value, qty, net_wgt, classification_code
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (freq, period, reporter_code, partner_code, flow_code, cmd_code)
            DO UPDATE SET
              primary_value = EXCLUDED.primary_value,
              qty = EXCLUDED.qty,
              net_wgt = EXCLUDED.net_wgt,
              classification_code = COALESCE(EXCLUDED.classification_code, trade_obs.classification_code)
            """,
            parsed,
        )
    refresh_store_summaries(conn)
    return len(parsed)


def slice_recorded(conn, freq: str, period: str, slice_key: str) -> bool:
    row = conn.execute(
        """
        SELECT 1 FROM slice_index
        WHERE freq = %s AND period = %s AND slice_key = %s
        """,
        (freq, period, slice_key),
    ).fetchone()
    return row is not None


def mark_slice(
    conn,
    freq: str,
    period: str,
    slice_key: str,
    row_count: int,
    truncated: bool | None = None,
):
    if truncated is None:
        truncated = row_count >= PREVIEW_CAP
    ensure_period(conn, freq, period)
    conn.execute(
        """
        INSERT INTO slice_index (freq, period, slice_key, row_count, truncated, fetched_at)
        VALUES (%s, %s, %s, %s, %s, NOW())
        ON CONFLICT (freq, period, slice_key)
        DO UPDATE SET
          row_count = EXCLUDED.row_count,
          truncated = EXCLUDED.truncated,
          fetched_at = NOW()
        """,
        (freq, period, slice_key, row_count, truncated),
    )


def _iso_code(value, length: int) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if len(text) != length:
        return None
    return text


def refresh_store_summaries(conn) -> None:
    conn.execute("DELETE FROM stored_reporters")
    conn.execute(
        """
        INSERT INTO stored_reporters (reporter_code)
        SELECT DISTINCT reporter_code FROM trade_obs
        """
    )
    conn.execute("DELETE FROM stored_hs_codes")
    conn.execute(
        """
        INSERT INTO stored_hs_codes (cmd_code, row_count)
        SELECT cmd_code, COUNT(*)::integer
        FROM trade_obs
        WHERE cmd_code <> 'TOTAL'
        GROUP BY cmd_code
        """
    )


def references_loaded(conn) -> bool:
    countries = conn.execute("SELECT COUNT(*) AS n FROM countries").fetchone()
    hs_codes = conn.execute("SELECT COUNT(*) AS n FROM hs_codes").fetchone()
    return bool(countries and countries["n"] and hs_codes and hs_codes["n"])


def load_references(conn, refresh: bool = False):
    if not refresh and references_loaded(conn):
        print("references already stored, skip")
        return
    reporters = get_json(REPORTERS).get("results") or []
    partners = get_json(PARTNERS).get("results") or []
    hs_rows = get_json(HS_LIST).get("results") or []

    countries = {}
    for row in reporters:
        code = int(row["reporterCode"])
        countries[code] = (
            code,
            _iso_code(row.get("reporterCodeIsoAlpha2"), 2),
            _iso_code(row.get("reporterCodeIsoAlpha3"), 3),
            row.get("reporterDesc") or row.get("text") or str(code),
            bool(row.get("isGroup")),
        )
    for row in partners:
        code = int(row["PartnerCode"])
        if code in countries:
            continue
        countries[code] = (
            code,
            _iso_code(row.get("PartnerCodeIsoAlpha2"), 2),
            _iso_code(row.get("PartnerCodeIsoAlpha3"), 3),
            row.get("PartnerDesc") or row.get("text") or str(code),
            bool(row.get("isGroup")),
        )
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO countries (code, iso2, iso3, name, is_group)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (code) DO UPDATE SET
              iso2 = EXCLUDED.iso2,
              iso3 = EXCLUDED.iso3,
              name = EXCLUDED.name,
              is_group = EXCLUDED.is_group
            """,
            list(countries.values()),
        )
        hs_values = []
        for row in hs_rows:
            code = str(row.get("id") or "")
            if not code:
                continue
            name = str(row.get("text") or code)
            level = int(row.get("aggrLevel") or 0)
            if level not in {0, 2, 4, 6}:
                continue
            hs_values.append((code, name, level))
        cur.executemany(
            """
            INSERT INTO hs_codes (code, name, aggr_level)
            VALUES (%s, %s, %s)
            ON CONFLICT (code) DO UPDATE SET
              name = EXCLUDED.name,
              aggr_level = EXCLUDED.aggr_level
            """,
            hs_values,
        )
    print(f"references countries={len(countries)} hs={len(hs_values)}")


def chapter_codes(conn) -> list[str]:
    rows = conn.execute(
        "SELECT code FROM hs_codes WHERE aggr_level = 2 ORDER BY code"
    ).fetchall()
    return [row["code"] for row in rows]


def stored_reporters(conn, freq: str, period: str) -> list[int]:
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


def ingest_period(conn, spec: dict, refresh: bool = False):
    freq = spec["freq"]
    period = spec["period"]
    print(f"ingest {spec['kind']} {freq} {period}")
    stored_period = conn.execute(
        "SELECT reporter_count FROM periods WHERE freq = %s AND period = %s",
        (freq, period),
    ).fetchone()
    if refresh or not stored_period:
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
    else:
        reporter_codes = stored_reporters(conn, freq, period)
        print(f"  availability already stored, {len(reporter_codes)} reporters")

    for flow in ("X", "M"):
        slice_key = f"total_world_{flow}"
        if not refresh and slice_recorded(conn, freq, period, slice_key):
            print(f"  total world {flow}: skip stored slice")
            continue
        rows = preview(freq, period=period, cmdCode="TOTAL", flowCode=flow, partnerCode=0)
        stored = upsert_obs(conn, rows)
        mark_slice(conn, freq, period, slice_key, stored)
        print(f"  total world {flow}: {stored}")

    chapters = chapter_codes(conn)
    if len(reporter_codes) <= 8:
        for reporter in reporter_codes:
            for flow in ("X", "M"):
                slice_key = f"ag2_{reporter}_{flow}"
                if not refresh and slice_recorded(conn, freq, period, slice_key):
                    print(f"  ag2 reporter {reporter} {flow}: skip stored slice")
                    continue
                rows = preview(
                    freq,
                    reporterCode=reporter,
                    period=period,
                    partnerCode=0,
                    flowCode=flow,
                    cmdCode="AG2",
                )
                stored = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, slice_key, stored)
                print(f"  ag2 reporter {reporter} {flow}: {stored}")
    else:
        for chapter in chapters:
            for flow in ("X", "M"):
                slice_key = f"ag2_chapter_{chapter}_{flow}"
                if not refresh and slice_recorded(conn, freq, period, slice_key):
                    print(f"  ag2 chapter {chapter} {flow}: skip stored slice")
                    continue
                rows = preview(
                    freq,
                    period=period,
                    partnerCode=0,
                    flowCode=flow,
                    cmdCode=chapter,
                )
                stored = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, slice_key, stored)
                print(f"  ag2 chapter {chapter} {flow}: {stored}")

    for i in range(0, len(VOLUME_HS6), VOLUME_BATCH):
        batch = VOLUME_HS6[i : i + VOLUME_BATCH]
        slice_key = f"volume_{'_'.join(batch)}"
        stored = 0
        if not refresh and slice_recorded(conn, freq, period, slice_key):
            print(f"  volume {batch}: skip stored slice")
            row = conn.execute(
                """
                SELECT row_count FROM slice_index
                WHERE freq = %s AND period = %s AND slice_key = %s
                """,
                (freq, period, slice_key),
            ).fetchone()
            stored = row["row_count"] if row else 0
        else:
            rows = preview(
                freq,
                period=period,
                partnerCode=0,
                flowCode="X",
                cmdCode=",".join(batch),
            )
            stored = upsert_obs(conn, rows)
            mark_slice(conn, freq, period, slice_key, stored)
            print(f"  volume {batch}: {stored}")
        if stored >= PREVIEW_CAP:
            for code in batch:
                code_key = f"volume_{code}"
                if not refresh and slice_recorded(conn, freq, period, code_key):
                    print(f"  volume {code}: skip stored slice")
                    continue
                rows = preview(
                    freq,
                    period=period,
                    partnerCode=0,
                    flowCode="X",
                    cmdCode=code,
                )
                stored_code = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, code_key, stored_code)
                print(f"  volume {code}: {stored_code}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    apply_schema()
    lock_conn = hold_ingest_lock()
    try:
        with get_conn() as conn:
            load_references(conn, refresh=args.refresh)
        for spec in prior_periods():
            with get_conn() as conn:
                ingest_period(conn, spec, refresh=args.refresh)
        print("ingest complete")
    finally:
        release_ingest_lock(lock_conn)


if __name__ == "__main__":
    main()
