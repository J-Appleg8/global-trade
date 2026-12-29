from datetime import date

from comtrade import HS_LIST, PARTNERS, REPORTERS, availability, get_json, parse_obs, preview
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
            "label": f"Prior month ({month_label})",
        },
        {
            "kind": "prior_year",
            "freq": "A",
            "period": year_period,
            "label": f"Prior year ({year_period})",
        },
    ]


def upsert_obs(conn, rows: list[dict]) -> int:
    parsed = [item for item in (parse_obs(row) for row in rows) if item]
    if not parsed:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO trade_obs (
              freq, period, reporter_code, partner_code, flow_code, cmd_code,
              primary_value, qty, net_wgt
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (freq, period, reporter_code, partner_code, flow_code, cmd_code)
            DO UPDATE SET
              primary_value = EXCLUDED.primary_value,
              qty = EXCLUDED.qty,
              net_wgt = EXCLUDED.net_wgt
            """,
            parsed,
        )
    return len(parsed)


def mark_slice(conn, freq: str, period: str, slice_key: str, row_count: int):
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
        (freq, period, slice_key, row_count, row_count >= PREVIEW_CAP),
    )


def load_references(conn):
    reporters = get_json(REPORTERS).get("results") or []
    partners = get_json(PARTNERS).get("results") or []
    hs_rows = get_json(HS_LIST).get("results") or []

    countries = {}
    for row in reporters:
        code = int(row["reporterCode"])
        countries[code] = (
            code,
            row.get("reporterCodeIsoAlpha2"),
            row.get("reporterCodeIsoAlpha3"),
            row.get("reporterDesc") or row.get("text") or str(code),
            bool(row.get("isGroup")),
        )
    for row in partners:
        code = int(row["PartnerCode"])
        if code in countries:
            continue
        countries[code] = (
            code,
            row.get("PartnerCodeIsoAlpha2"),
            row.get("PartnerCodeIsoAlpha3"),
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


def ingest_period(conn, spec: dict):
    freq = spec["freq"]
    period = spec["period"]
    print(f"ingest {spec['kind']} {freq} {period}")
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

    for flow in ("X", "M"):
        rows = preview(freq, period=period, cmdCode="TOTAL", flowCode=flow, partnerCode=0)
        stored = upsert_obs(conn, rows)
        mark_slice(conn, freq, period, f"total_world_{flow}", stored)
        print(f"  total world {flow}: {stored}")

    chapters = chapter_codes(conn)
    if len(reporter_codes) <= 8:
        for reporter in reporter_codes:
            for flow in ("X", "M"):
                rows = preview(
                    freq,
                    reporterCode=reporter,
                    period=period,
                    partnerCode=0,
                    flowCode=flow,
                    cmdCode="AG2",
                )
                stored = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, f"ag2_{reporter}_{flow}", stored)
                print(f"  ag2 reporter {reporter} {flow}: {stored}")
    else:
        for chapter in chapters:
            for flow in ("X", "M"):
                rows = preview(
                    freq,
                    period=period,
                    partnerCode=0,
                    flowCode=flow,
                    cmdCode=chapter,
                )
                stored = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, f"ag2_chapter_{chapter}_{flow}", stored)
                print(f"  ag2 chapter {chapter} {flow}: {stored}")

    for i in range(0, len(VOLUME_HS6), VOLUME_BATCH):
        batch = VOLUME_HS6[i : i + VOLUME_BATCH]
        rows = preview(
            freq,
            period=period,
            partnerCode=0,
            flowCode="X",
            cmdCode=",".join(batch),
        )
        stored = upsert_obs(conn, rows)
        mark_slice(conn, freq, period, f"volume_{'_'.join(batch)}", stored)
        print(f"  volume {batch}: {stored}")
        if stored >= PREVIEW_CAP:
            for code in batch:
                rows = preview(
                    freq,
                    period=period,
                    partnerCode=0,
                    flowCode="X",
                    cmdCode=code,
                )
                stored = upsert_obs(conn, rows)
                mark_slice(conn, freq, period, f"volume_{code}", stored)
                print(f"  volume {code}: {stored}")


def main():
    apply_schema()
    with get_conn() as conn:
        load_references(conn)
    for spec in prior_periods():
        with get_conn() as conn:
            ingest_period(conn, spec)
    print("ingest complete")


if __name__ == "__main__":
    main()
