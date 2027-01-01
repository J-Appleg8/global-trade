import os
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from db import apply_schema, get_conn
from ingest import VOLUME_HS6

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIST = os.path.realpath(os.path.join(ROOT, "frontend", "dist"))

app = FastAPI(title="Global trade map")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

PeriodKind = Literal["prior_month", "prior_year"]
Metric = Literal["export_value", "export_volume", "top_export", "top_import"]
Flow = Literal["X", "M"]
DEFAULT_PAGE = 50
MAX_PAGE = 500
MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


@app.on_event("startup")
def startup():
    apply_schema()


def catalog_period(conn, freq: str, period: str) -> dict | None:
    return conn.execute(
        """
        SELECT freq, period, label, reporter_count
        FROM periods
        WHERE freq = %s AND period = %s
        """,
        (freq, period),
    ).fetchone()


def latest_period(conn, freq: str) -> dict | None:
    return conn.execute(
        """
        SELECT freq, period, label, reporter_count
        FROM periods
        WHERE freq = %s
        ORDER BY period DESC
        LIMIT 1
        """,
        (freq,),
    ).fetchone()


def alias_period(conn, kind: str) -> dict:
    freq = "M" if kind == "prior_month" else "A"
    row = latest_period(conn, freq)
    if not row:
        raise HTTPException(status_code=503, detail="Trade slices are not loaded yet")
    return row


def period_payload(conn, stored: dict | None, freq: str, period: str, kind: str | None) -> dict:
    reporter_count = stored_reporter_count(conn, freq, period)
    return {
        "kind": kind,
        "id": f"{freq}:{period}",
        "freq": freq,
        "period": period,
        "label": stored["label"] if stored else period_label(freq, period),
        "reporter_count": reporter_count,
        "available": reporter_count > 0,
    }


def period_label(freq: str, period: str) -> str:
    if freq == "A":
        return f"Year {period}"
    month = int(period[4:6])
    return f"{MONTH_NAMES[month - 1]} {period[:4]}"


def parse_period_token(token: str) -> tuple[str | None, str | None, str | None]:
    if token in ("prior_month", "prior_year"):
        return token, None, None
    if token.startswith("A:") and len(token) == 6 and token[2:].isdigit():
        return None, "A", token[2:]
    if token.startswith("M:") and len(token) == 8 and token[2:].isdigit():
        return None, "M", token[2:]
    if token.isdigit() and len(token) == 4:
        return None, "A", token
    if token.isdigit() and len(token) == 6:
        return None, "M", token
    raise HTTPException(status_code=400, detail="Unknown period format")


def stored_reporter_count(conn, freq: str, period: str) -> int:
    row = conn.execute(
        """
        SELECT COUNT(DISTINCT reporter_code) AS n
        FROM trade_obs
        WHERE freq = %s AND period = %s AND partner_code = 0 AND cmd_code = 'TOTAL'
        """,
        (freq, period),
    ).fetchone()
    return row["n"] if row else 0


def resolve_period(conn, token: str) -> dict:
    kind, freq, period = parse_period_token(token)
    if kind:
        stored = alias_period(conn, kind)
        return period_payload(conn, stored, stored["freq"], stored["period"], kind)
    stored = catalog_period(conn, freq, period)
    latest = latest_period(conn, freq)
    alias = None
    if latest and latest["period"] == period:
        alias = "prior_month" if freq == "M" else "prior_year"
    return period_payload(conn, stored, freq, period, alias)


def catalog_rows(conn) -> list[dict]:
    return conn.execute(
        """
        SELECT freq, period, label, reporter_count
        FROM periods
        ORDER BY freq, period
        """
    ).fetchall()


def stored_reporter_counts(conn) -> dict[tuple[str, str], int]:
    rows = conn.execute(
        """
        SELECT freq, period, COUNT(DISTINCT reporter_code) AS n
        FROM trade_obs
        WHERE partner_code = 0 AND cmd_code = 'TOTAL'
        GROUP BY freq, period
        """
    ).fetchall()
    return {(row["freq"], row["period"]): row["n"] for row in rows}


def latest_from_catalog(rows: list[dict], freq: str) -> dict | None:
    matching = [row for row in rows if row["freq"] == freq]
    if not matching:
        return None
    return max(matching, key=lambda row: row["period"])


def timeline_stops(conn) -> list[dict]:
    stored_rows = catalog_rows(conn)
    counts = stored_reporter_counts(conn)
    years = [int(row["period"][:4]) for row in stored_rows]
    if not years:
        return []
    latest_month = latest_from_catalog(stored_rows, "M")
    latest_year = latest_from_catalog(stored_rows, "A")
    catalog = {(row["freq"], row["period"]): row for row in stored_rows}
    start_year = min(years) - 1
    end_year = max(years) + 1
    stops = []
    for year in range(start_year, end_year + 1):
        for month in range(1, 13):
            stops.append(
                period_stop_from_maps(
                    "M",
                    f"{year}{month:02d}",
                    catalog,
                    counts,
                    latest_month,
                    latest_year,
                )
            )
        stops.append(
            period_stop_from_maps(
                "A",
                str(year),
                catalog,
                counts,
                latest_month,
                latest_year,
            )
        )
    return stops


def period_stop_from_maps(
    freq: str,
    period: str,
    catalog: dict[tuple[str, str], dict],
    counts: dict[tuple[str, str], int],
    latest_month: dict | None,
    latest_year: dict | None,
) -> dict:
    stored = catalog.get((freq, period))
    reporter_count = counts.get((freq, period), 0)
    alias = None
    if freq == "M" and latest_month and latest_month["period"] == period:
        alias = "prior_month"
    if freq == "A" and latest_year and latest_year["period"] == period:
        alias = "prior_year"
    return {
        "id": f"{freq}:{period}",
        "kind": alias,
        "freq": freq,
        "period": period,
        "label": stored["label"] if stored else period_label(freq, period),
        "grain": "year" if freq == "A" else "month",
        "available": reporter_count > 0,
        "reporter_count": reporter_count,
    }


def page_args(limit: int, offset: int) -> tuple[int, int]:
    if limit < 1 or limit > MAX_PAGE:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 500")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset must be 0 or greater")
    return limit, offset


def page_rows(rows: list, limit: int, offset: int) -> tuple[list, int]:
    return rows[offset : offset + limit], len(rows)


def as_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def json_number(value):
    number = as_decimal(value)
    if number is None:
        return None
    return format(number, "f")


def country_lookup(conn) -> dict[int, dict]:
    rows = conn.execute(
        "SELECT code, iso2, iso3, name, is_group FROM countries"
    ).fetchall()
    return {row["code"]: row for row in rows}


def hs_lookup(conn) -> dict[str, str]:
    rows = conn.execute("SELECT code, name FROM hs_codes").fetchall()
    return {row["code"]: row["name"] for row in rows}


def hs_row(conn, cmd_code: str) -> dict | None:
    return conn.execute(
        "SELECT code, name, aggr_level FROM hs_codes WHERE code = %s",
        (cmd_code,),
    ).fetchone()


def observation_count(conn) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()
    return int(row["n"]) if row else 0


def flow_totals(conn, freq: str, period: str, reporter: int) -> dict:
    rows = conn.execute(
        """
        SELECT flow_code, primary_value
        FROM trade_obs
        WHERE freq = %s AND period = %s AND reporter_code = %s
          AND partner_code = 0 AND cmd_code = 'TOTAL'
        """,
        (freq, period, reporter),
    ).fetchall()
    totals = {"imports": None, "exports": None}
    for row in rows:
        if row["flow_code"] == "X":
            totals["exports"] = json_number(row["primary_value"])
        elif row["flow_code"] == "M":
            totals["imports"] = json_number(row["primary_value"])
    return totals


def named_partners(countries: dict[int, dict], rows: list[dict]) -> list[dict]:
    partners = []
    for row in rows:
        country = countries.get(row["partner_code"])
        if not country or country["is_group"]:
            continue
        partners.append(
            {
                "code": row["partner_code"],
                "iso3": country["iso3"],
                "name": country["name"],
                "value": json_number(row["primary_value"]),
                "_sort": as_decimal(row["primary_value"]) or Decimal(0),
            }
        )
    partners.sort(key=lambda item: item["_sort"], reverse=True)
    for item in partners:
        item.pop("_sort", None)
    return partners


def top_products(conn, hs_names: dict[str, str], freq: str, period: str, reporter: int, flow: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT t.cmd_code, t.primary_value
        FROM trade_obs t
        JOIN hs_codes h ON h.code = t.cmd_code
        WHERE t.freq = %s AND t.period = %s AND t.reporter_code = %s
          AND t.partner_code = 0 AND t.flow_code = %s
          AND t.cmd_code <> 'TOTAL' AND h.aggr_level = 2
        ORDER BY t.primary_value DESC NULLS LAST
        LIMIT 10
        """,
        (freq, period, reporter, flow),
    ).fetchall()
    return [
        {
            "code": row["cmd_code"],
            "name": hs_names.get(row["cmd_code"], row["cmd_code"]),
            "value": json_number(row["primary_value"]),
        }
        for row in rows
    ]


def stored_partners(
    conn,
    freq: str,
    period: str,
    reporter: int,
    flow: str,
    cmd_code: str,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict]:
    sql = """
        SELECT t.partner_code, t.primary_value
        FROM trade_obs t
        JOIN countries c ON c.code = t.partner_code
        WHERE t.freq = %s AND t.period = %s AND t.reporter_code = %s
          AND t.flow_code = %s AND t.cmd_code = %s AND t.partner_code <> 0
          AND c.is_group = FALSE
        ORDER BY t.primary_value DESC NULLS LAST, t.partner_code
    """
    params: list = [freq, period, reporter, flow, cmd_code]
    if limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend([limit, offset])
    return conn.execute(sql, params).fetchall()


def stored_partner_count(
    conn, freq: str, period: str, reporter: int, flow: str, cmd_code: str
) -> int:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM trade_obs t
        JOIN countries c ON c.code = t.partner_code
        WHERE t.freq = %s AND t.period = %s AND t.reporter_code = %s
          AND t.flow_code = %s AND t.cmd_code = %s AND t.partner_code <> 0
          AND c.is_group = FALSE
        """,
        (freq, period, reporter, flow, cmd_code),
    ).fetchone()
    return int(row["n"]) if row else 0


def partner_slice_status(conn, freq: str, period: str, reporter: int) -> dict:
    present = {
        row["flow_code"]
        for row in conn.execute(
            """
            SELECT DISTINCT flow_code
            FROM trade_obs
            WHERE freq = %s AND period = %s AND reporter_code = %s
              AND cmd_code = 'TOTAL' AND partner_code <> 0
            """,
            (freq, period, reporter),
        ).fetchall()
    }
    slices = {
        row["slice_key"]: row
        for row in conn.execute(
            """
            SELECT slice_key, row_count, truncated
            FROM slice_index
            WHERE freq = %s AND period = %s
              AND slice_key IN (%s, %s)
            """,
            (freq, period, f"partners_{reporter}_X", f"partners_{reporter}_M"),
        ).fetchall()
    }
    export_present = "X" in present
    import_present = "M" in present
    export_slice = slices.get(f"partners_{reporter}_X")
    import_slice = slices.get(f"partners_{reporter}_M")
    missing_flows = []
    if not export_present:
        missing_flows.append("export")
    if not import_present:
        missing_flows.append("import")
    available = export_present and import_present
    if available:
        message = None
    elif missing_flows == ["export", "import"]:
        message = "No stored partner slice for this reporter and period."
    elif missing_flows == ["export"]:
        message = "No stored partner export slice for this reporter and period."
    else:
        message = "No stored partner import slice for this reporter and period."
    return {
        "available": available,
        "export_present": export_present,
        "import_present": import_present,
        "truncated": bool(
            (export_slice and export_slice["truncated"])
            or (import_slice and import_slice["truncated"])
        ),
        "message": message,
    }


def named_country(countries: dict[int, dict], code: int) -> dict | None:
    country = countries.get(code)
    if not country or country["is_group"]:
        return None
    return country


def partner_balance_rows(
    conn,
    countries: dict[int, dict],
    freq: str,
    period: str,
    reporter: int,
    limit: int | None = None,
    offset: int = 0,
) -> tuple[list[dict], int]:
    count_row = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM (
          SELECT t.partner_code
          FROM trade_obs t
          JOIN countries c ON c.code = t.partner_code
          WHERE t.freq = %s AND t.period = %s AND t.reporter_code = %s
            AND t.cmd_code = 'TOTAL' AND t.partner_code <> 0
            AND c.is_group = FALSE
          GROUP BY t.partner_code
        ) ranked
        """,
        (freq, period, reporter),
    ).fetchone()
    total = int(count_row["n"]) if count_row else 0
    sql = """
        SELECT t.partner_code,
               SUM(CASE WHEN t.flow_code = 'X' THEN COALESCE(t.primary_value, 0) ELSE 0 END) AS exports,
               SUM(CASE WHEN t.flow_code = 'M' THEN COALESCE(t.primary_value, 0) ELSE 0 END) AS imports
        FROM trade_obs t
        JOIN countries c ON c.code = t.partner_code
        WHERE t.freq = %s AND t.period = %s AND t.reporter_code = %s
          AND t.cmd_code = 'TOTAL' AND t.partner_code <> 0
          AND c.is_group = FALSE
        GROUP BY t.partner_code
        ORDER BY (
          SUM(CASE WHEN t.flow_code = 'X' THEN COALESCE(t.primary_value, 0) ELSE 0 END)
          - SUM(CASE WHEN t.flow_code = 'M' THEN COALESCE(t.primary_value, 0) ELSE 0 END)
        ) DESC, t.partner_code
    """
    params: list = [freq, period, reporter]
    if limit is not None:
        sql += " LIMIT %s OFFSET %s"
        params.extend([limit, offset])
    rows = conn.execute(sql, params).fetchall()
    partners = []
    for row in rows:
        country = named_country(countries, row["partner_code"])
        if not country:
            continue
        exports = as_decimal(row["exports"] or 0) or Decimal(0)
        imports = as_decimal(row["imports"] or 0) or Decimal(0)
        partners.append(
            {
                "code": row["partner_code"],
                "iso3": country["iso3"],
                "name": country["name"],
                "exports": json_number(exports),
                "imports": json_number(imports),
                "balance": json_number(exports - imports),
            }
        )
    return partners, total


def top_partner_rows(conn, countries: dict[int, dict], freq: str, period: str) -> list[dict]:
    rows = conn.execute(
        """
        SELECT reporter_code, partner_code,
               SUM(CASE WHEN flow_code = 'X' THEN COALESCE(primary_value, 0) ELSE 0 END) AS exports,
               SUM(CASE WHEN flow_code = 'M' THEN COALESCE(primary_value, 0) ELSE 0 END) AS imports,
               SUM(COALESCE(primary_value, 0)) AS total_trade
        FROM trade_obs
        WHERE freq = %s AND period = %s AND cmd_code = 'TOTAL' AND partner_code <> 0
        GROUP BY reporter_code, partner_code
        """,
        (freq, period),
    ).fetchall()
    best: dict[int, dict] = {}
    for row in rows:
        reporter = named_country(countries, row["reporter_code"])
        partner = named_country(countries, row["partner_code"])
        if not reporter or not partner:
            continue
        total_trade = as_decimal(row["total_trade"] or 0) or Decimal(0)
        current = best.get(row["reporter_code"])
        if current is None or total_trade > current["_total"]:
            best[row["reporter_code"]] = {
                "reporter_code": row["reporter_code"],
                "reporter_iso3": reporter["iso3"],
                "reporter_name": reporter["name"],
                "partner_code": row["partner_code"],
                "partner_iso3": partner["iso3"],
                "partner_name": partner["name"],
                "exports": json_number(row["exports"] or 0),
                "imports": json_number(row["imports"] or 0),
                "total_trade": json_number(total_trade),
                "_total": total_trade,
            }
    ranked = list(best.values())
    ranked.sort(key=lambda item: item["reporter_name"])
    for item in ranked:
        item.pop("_total", None)
    return ranked


def country_yoy(conn, reporter: int) -> dict:
    month_row = latest_period(conn, "M")
    year_row = latest_period(conn, "A")
    if not month_row or not year_row:
        return {
            "available": False,
            "prior_month": None,
            "prior_year": None,
            "note": "Year-over-year comparison needs reporter totals in both the prior month and the prior year.",
        }
    month = period_payload(conn, month_row, month_row["freq"], month_row["period"], "prior_month")
    year = period_payload(conn, year_row, year_row["freq"], year_row["period"], "prior_year")
    month_totals = flow_totals(conn, month["freq"], month["period"], reporter)
    year_totals = flow_totals(conn, year["freq"], year["period"], reporter)
    month_present = month_totals["imports"] is not None or month_totals["exports"] is not None
    year_present = year_totals["imports"] is not None or year_totals["exports"] is not None
    available = month_present and year_present
    return {
        "available": available,
        "prior_month": {"period": month, "imports": month_totals["imports"], "exports": month_totals["exports"]},
        "prior_year": {"period": year, "imports": year_totals["imports"], "exports": year_totals["exports"]},
        "note": (
            "Both stored periods have reporter totals. A month and a year are different lengths, so this is a stored-period comparison, not a like-for-like annual rate."
            if available
            else "Year-over-year comparison needs reporter totals in both the prior month and the prior year."
        ),
    }


def product_yoy(
    conn,
    countries: dict[int, dict],
    cmd_code: str,
    flow: str,
    limit: int = DEFAULT_PAGE,
    offset: int = 0,
) -> dict:
    limit, offset = page_args(limit, offset)
    month_row = latest_period(conn, "M")
    year_row = latest_period(conn, "A")
    if not month_row or not year_row:
        return {
            "available": False,
            "prior_month": None,
            "prior_year": None,
            "reporters": [],
            "total": 0,
            "limit": limit,
            "offset": offset,
            "note": "Year-over-year comparison needs this product in both the prior month and the prior year.",
        }
    month = period_payload(conn, month_row, month_row["freq"], month_row["period"], "prior_month")
    year = period_payload(conn, year_row, year_row["freq"], year_row["period"], "prior_year")
    rows = conn.execute(
        """
        SELECT m.reporter_code,
               m.primary_value AS month_value,
               y.primary_value AS year_value
        FROM trade_obs m
        JOIN trade_obs y
          ON y.reporter_code = m.reporter_code
         AND y.partner_code = 0
         AND y.flow_code = m.flow_code
         AND y.cmd_code = m.cmd_code
         AND y.freq = %s AND y.period = %s
        WHERE m.freq = %s AND m.period = %s
          AND m.partner_code = 0
          AND m.flow_code = %s
          AND m.cmd_code = %s
        ORDER BY y.primary_value DESC NULLS LAST
        """,
        (year["freq"], year["period"], month["freq"], month["period"], flow, cmd_code),
    ).fetchall()
    reporters = []
    for row in rows:
        country = countries.get(row["reporter_code"])
        if not country or country["is_group"]:
            continue
        reporters.append(
            {
                "code": row["reporter_code"],
                "iso3": country["iso3"],
                "name": country["name"],
                "prior_month": json_number(row["month_value"]),
                "prior_year": json_number(row["year_value"]),
            }
        )
    available = bool(reporters)
    page, total = page_rows(reporters, limit, offset)
    return {
        "available": available,
        "prior_month": month,
        "prior_year": year,
        "reporters": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "note": (
            "Both stored periods have this product for the listed reporters. A month and a year are different lengths, so this is a stored-period comparison, not a like-for-like annual rate."
            if available
            else "Year-over-year comparison needs this product in both the prior month and the prior year."
        ),
    }


@app.get("/api/meta")
def meta():
    with get_conn() as conn:
        periods = conn.execute(
            """
            SELECT freq, period, label, reporter_count
            FROM periods
            ORDER BY freq, period
            """
        ).fetchall()
        aliases = {}
        for kind, freq in (("prior_month", "M"), ("prior_year", "A")):
            latest = latest_period(conn, freq)
            if latest:
                aliases[kind] = period_payload(
                    conn, latest, latest["freq"], latest["period"], kind
                )
        counts = stored_reporter_counts(conn)
        totals = {"n": observation_count(conn)}
        truncated = conn.execute(
            "SELECT COUNT(*) AS n FROM slice_index WHERE truncated"
        ).fetchone()
        period_payloads = [
            {
                "kind": None,
                "id": f"{row['freq']}:{row['period']}",
                "freq": row["freq"],
                "period": row["period"],
                "label": row["label"],
                "reporter_count": counts.get((row["freq"], row["period"]), 0),
            }
            for row in periods
        ]
    return {
        "source": "UN Comtrade",
        "preview_cap": 500,
        "observation_count": totals["n"] if totals else 0,
        "truncated_slices": truncated["n"] if truncated else 0,
        "periods": period_payloads,
        "aliases": aliases,
        "volume_products": VOLUME_HS6,
        "notes": [
            "Preview calls return at most 500 rows and need no API key.",
            "A latest calendar month can have few reporters because Comtrade publication lags.",
            "Export volume is net weight of a stored HS6 bulk-product basket, not total tonnage.",
            "Countries with no published reporter row are shown as missing.",
        ],
    }


@app.get("/api/timeline")
def timeline():
    with get_conn() as conn:
        stops = timeline_stops(conn)
        count = observation_count(conn)
    return {
        "source": "UN Comtrade",
        "observation_count": count,
        "stops": stops,
    }


def coverage_limits(conn) -> dict:
    catalog_hs6 = conn.execute(
        "SELECT COUNT(*) AS n FROM hs_codes WHERE aggr_level = 6"
    ).fetchone()["n"]
    stored_hs6 = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM stored_hs_codes s
        JOIN hs_codes h ON h.code = s.cmd_code
        WHERE h.aggr_level = 6
        """
    ).fetchone()["n"]
    stored_chapters = conn.execute(
        """
        SELECT COUNT(*) AS n
        FROM stored_hs_codes s
        JOIN hs_codes h ON h.code = s.cmd_code
        WHERE h.aggr_level = 2
        """
    ).fetchone()["n"]
    stored_periods = conn.execute("SELECT COUNT(*) AS n FROM periods").fetchone()["n"]
    return {
        "preview_cap": 500,
        "observation_count": observation_count(conn),
        "stored_periods": stored_periods,
        "stored_chapter_codes": stored_chapters,
        "stored_hs6_codes": stored_hs6,
        "catalog_hs6_codes": catalog_hs6,
        "full_hs6_available": stored_hs6 >= catalog_hs6 and catalog_hs6 > 0,
        "notes": [
            "Preview ingest stored at most 500 rows per Comtrade call.",
            "The store has HS chapters and a 10-code HS6 export basket, not the full HS6 catalog.",
            "Trend queries cover only periods already stored in Postgres.",
        ],
    }


def build_map_payload(
    conn,
    spec: dict,
    metric: str,
    countries: dict[int, dict] | None = None,
    hs_names: dict[str, str] | None = None,
) -> dict:
    countries = countries if countries is not None else country_lookup(conn)
    hs_names = hs_names if hs_names is not None else hs_lookup(conn)
    freq = spec["freq"]
    per = spec["period"]

    totals = conn.execute(
        """
        SELECT reporter_code, flow_code, primary_value
        FROM trade_obs
        WHERE freq = %s AND period = %s AND partner_code = 0 AND cmd_code = 'TOTAL'
        """,
        (freq, per),
    ).fetchall()
    by_reporter: dict[int, dict] = {}
    for row in totals:
        item = by_reporter.setdefault(row["reporter_code"], {"exports": None, "imports": None})
        if row["flow_code"] == "X":
            item["exports"] = json_number(row["primary_value"])
        elif row["flow_code"] == "M":
            item["imports"] = json_number(row["primary_value"])

    metric_values: dict[int, dict] = {}
    if metric == "export_value":
        for code, item in by_reporter.items():
            metric_values[code] = {
                "value": item["exports"],
                "display": item["exports"],
                "product_code": None,
                "product_name": None,
            }
    elif metric == "export_volume":
        rows = conn.execute(
            """
            SELECT reporter_code, SUM(net_wgt) AS net_wgt
            FROM trade_obs
            WHERE freq = %s AND period = %s AND partner_code = 0
              AND flow_code = 'X' AND cmd_code = ANY(%s)
            GROUP BY reporter_code
            """,
            (freq, per, VOLUME_HS6),
        ).fetchall()
        for row in rows:
            metric_values[row["reporter_code"]] = {
                "value": json_number(row["net_wgt"]),
                "display": json_number(row["net_wgt"]),
                "product_code": None,
                "product_name": None,
            }
    else:
        flow = "X" if metric == "top_export" else "M"
        rows = conn.execute(
            """
            SELECT DISTINCT ON (t.reporter_code)
              t.reporter_code, t.cmd_code, t.primary_value
            FROM trade_obs t
            JOIN hs_codes h ON h.code = t.cmd_code
            WHERE t.freq = %s AND t.period = %s AND t.partner_code = 0
              AND t.flow_code = %s AND t.cmd_code <> 'TOTAL'
              AND h.aggr_level = 2
            ORDER BY t.reporter_code, t.primary_value DESC NULLS LAST
            """,
            (freq, per, flow),
        ).fetchall()
        for row in rows:
            metric_values[row["reporter_code"]] = {
                "value": json_number(row["primary_value"]),
                "display": row["cmd_code"],
                "product_code": row["cmd_code"],
                "product_name": hs_names.get(row["cmd_code"], row["cmd_code"]),
            }

    features = []
    for code, country in countries.items():
        if country["is_group"]:
            continue
        totals_item = by_reporter.get(code, {})
        metric_item = metric_values.get(code)
        missing = code not in by_reporter
        features.append(
            {
                "code": code,
                "iso2": country["iso2"],
                "iso3": country["iso3"],
                "name": country["name"],
                "missing": missing,
                "imports": totals_item.get("imports"),
                "exports": totals_item.get("exports"),
                "value": None if missing or not metric_item else metric_item["value"],
                "display": None if missing or not metric_item else metric_item["display"],
                "product_code": None if not metric_item else metric_item["product_code"],
                "product_name": None if not metric_item else metric_item["product_name"],
            }
        )

    collapsed = collapse_by_iso3(features)
    present = [item for item in collapsed if not item["missing"]]
    return {
        "source": "UN Comtrade",
        "period": spec,
        "metric": metric,
        "present_count": len(present),
        "missing_count": len(collapsed) - len(present),
        "countries": collapsed,
    }


def product_breakdown(conn, cmd_code: str, spec: dict, flow: str) -> list[dict]:
    hs_names = hs_lookup(conn)
    rows = conn.execute(
        """
        SELECT cmd_code,
               SUM(primary_value) AS primary_value,
               COUNT(DISTINCT reporter_code) AS reporter_count
        FROM trade_obs
        WHERE freq = %s AND period = %s AND partner_code = 0
          AND flow_code = %s
          AND cmd_code <> %s
          AND cmd_code LIKE %s
        GROUP BY cmd_code
        ORDER BY primary_value DESC NULLS LAST
        """,
        (spec["freq"], spec["period"], flow, cmd_code, f"{cmd_code}%"),
    ).fetchall()
    return [
        {
            "code": row["cmd_code"],
            "name": hs_names.get(row["cmd_code"], row["cmd_code"]),
            "value": json_number(row["primary_value"]),
            "reporter_count": row["reporter_count"],
        }
        for row in rows
    ]


@app.get("/api/map")
def world_map(
    period: str = Query("prior_year"),
    metric: Metric = Query("export_value"),
):
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        return build_map_payload(conn, spec, metric)


@app.get("/api/products")
def products_index(
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    limit, offset = page_args(limit, offset)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.cmd_code AS code,
                   COALESCE(h.name, s.cmd_code) AS name,
                   COALESCE(h.aggr_level, 0) AS aggr_level,
                   s.row_count
            FROM stored_hs_codes s
            LEFT JOIN hs_codes h ON h.code = s.cmd_code
            ORDER BY s.cmd_code
            """
        ).fetchall()
        page, total = page_rows(rows, limit, offset)
        limits = coverage_limits(conn)
    return {
        "source": "UN Comtrade",
        "products": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "limits": limits,
    }


@app.get("/api/products/{cmd_code}/breakdown")
def products_breakdown(
    cmd_code: str,
    period: str = Query("prior_year"),
    flow: Flow = Query("X"),
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    with get_conn() as conn:
        stored = conn.execute(
            "SELECT 1 FROM trade_obs WHERE cmd_code = %s LIMIT 1",
            (cmd_code,),
        ).fetchone()
        if not stored:
            raise HTTPException(status_code=404, detail="HS code is not in the stored preview rows")
        spec = resolve_period(conn, period)
        product = hs_row(conn, cmd_code)
        children = product_breakdown(conn, cmd_code, spec, flow)
        page, total = page_rows(children, *page_args(limit, offset))
        limits = coverage_limits(conn)
    return {
        "source": "UN Comtrade",
        "period": spec,
        "flow": flow,
        "product": {
            "code": cmd_code,
            "name": product["name"] if product else cmd_code,
            "aggr_level": product["aggr_level"] if product else None,
        },
        "children": page,
        "child_count": total,
        "limit": limit,
        "offset": offset,
        "limits": limits,
    }


@app.get("/api/products/{cmd_code}")
def products_detail(
    cmd_code: str,
    period: str = Query("prior_year"),
    flow: Flow = Query("X"),
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    detail = product_detail(cmd_code, period, flow, limit, offset)
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        children = product_breakdown(conn, cmd_code, spec, flow)
        page, total = page_rows(children, *page_args(limit, offset))
        detail["breakdown"] = page
        detail["breakdown_total"] = total
        detail["limit"] = limit
        detail["offset"] = offset
        detail["limits"] = coverage_limits(conn)
        detail["trend"] = product_trend_payload(conn, cmd_code, flow)
    return detail


def _period_pairs(stops: list[dict]) -> list[tuple[str, str]]:
    return [(stop["freq"], stop["period"]) for stop in stops if stop["available"]]


def trend_map_snapshots(conn, stops: list[dict], metric: str) -> dict[str, dict]:
    countries = country_lookup(conn)
    hs_names = hs_lookup(conn)
    available = [stop for stop in stops if stop["available"]]
    pairs = _period_pairs(available)
    if not pairs:
        return {}
    totals_by_period: dict[tuple[str, str], dict[int, dict]] = {}
    for row in conn.execute(
        """
        SELECT freq, period, reporter_code, flow_code, primary_value
        FROM trade_obs
        WHERE partner_code = 0 AND cmd_code = 'TOTAL'
          AND (freq, period) IN (SELECT * FROM unnest(%s::text[], %s::text[]))
        """,
        ([freq for freq, _ in pairs], [period for _, period in pairs]),
    ).fetchall():
        bucket = totals_by_period.setdefault((row["freq"], row["period"]), {})
        item = bucket.setdefault(row["reporter_code"], {"exports": None, "imports": None})
        if row["flow_code"] == "X":
            item["exports"] = json_number(row["primary_value"])
        elif row["flow_code"] == "M":
            item["imports"] = json_number(row["primary_value"])

    metric_by_period: dict[tuple[str, str], dict[int, dict]] = {
        (stop["freq"], stop["period"]): {} for stop in available
    }
    if metric == "export_value":
        for key, reporters in totals_by_period.items():
            for code, item in reporters.items():
                metric_by_period[key][code] = {
                    "value": item["exports"],
                    "display": item["exports"],
                    "product_code": None,
                    "product_name": None,
                }
    elif metric == "export_volume":
        for row in conn.execute(
            """
            SELECT freq, period, reporter_code, SUM(net_wgt) AS net_wgt
            FROM trade_obs
            WHERE partner_code = 0 AND flow_code = 'X' AND cmd_code = ANY(%s)
              AND (freq, period) IN (SELECT * FROM unnest(%s::text[], %s::text[]))
            GROUP BY freq, period, reporter_code
            """,
            (VOLUME_HS6, [freq for freq, _ in pairs], [period for _, period in pairs]),
        ).fetchall():
            metric_by_period[(row["freq"], row["period"])][row["reporter_code"]] = {
                "value": json_number(row["net_wgt"]),
                "display": json_number(row["net_wgt"]),
                "product_code": None,
                "product_name": None,
            }
    else:
        flow = "X" if metric == "top_export" else "M"
        for row in conn.execute(
            """
            SELECT DISTINCT ON (t.freq, t.period, t.reporter_code)
              t.freq, t.period, t.reporter_code, t.cmd_code, t.primary_value
            FROM trade_obs t
            JOIN hs_codes h ON h.code = t.cmd_code
            WHERE t.partner_code = 0 AND t.flow_code = %s AND t.cmd_code <> 'TOTAL'
              AND h.aggr_level = 2
              AND (t.freq, t.period) IN (SELECT * FROM unnest(%s::text[], %s::text[]))
            ORDER BY t.freq, t.period, t.reporter_code, t.primary_value DESC NULLS LAST
            """,
            (flow, [freq for freq, _ in pairs], [period for _, period in pairs]),
        ).fetchall():
            metric_by_period[(row["freq"], row["period"])][row["reporter_code"]] = {
                "value": json_number(row["primary_value"]),
                "display": row["cmd_code"],
                "product_code": row["cmd_code"],
                "product_name": hs_names.get(row["cmd_code"], row["cmd_code"]),
            }

    snapshots = {}
    for stop in available:
        spec = {
            "kind": stop["kind"],
            "id": stop["id"],
            "freq": stop["freq"],
            "period": stop["period"],
            "label": stop["label"],
            "reporter_count": stop["reporter_count"],
            "available": stop["available"],
        }
        key = (stop["freq"], stop["period"])
        snapshots[stop["id"]] = assemble_map_payload(
            spec,
            metric,
            countries,
            totals_by_period.get(key, {}),
            metric_by_period.get(key, {}),
        )
    return snapshots


def assemble_map_payload(
    spec: dict,
    metric: str,
    countries: dict[int, dict],
    by_reporter: dict[int, dict],
    metric_values: dict[int, dict],
) -> dict:
    features = []
    for code, country in countries.items():
        if country["is_group"]:
            continue
        totals_item = by_reporter.get(code, {})
        metric_item = metric_values.get(code)
        missing = code not in by_reporter
        features.append(
            {
                "code": code,
                "iso2": country["iso2"],
                "iso3": country["iso3"],
                "name": country["name"],
                "missing": missing,
                "imports": totals_item.get("imports"),
                "exports": totals_item.get("exports"),
                "value": None if missing or not metric_item else metric_item["value"],
                "display": None if missing or not metric_item else metric_item["display"],
                "product_code": None if not metric_item else metric_item["product_code"],
                "product_name": None if not metric_item else metric_item["product_name"],
            }
        )
    collapsed = collapse_by_iso3(features)
    present = [item for item in collapsed if not item["missing"]]
    return {
        "source": "UN Comtrade",
        "period": spec,
        "metric": metric,
        "present_count": len(present),
        "missing_count": len(collapsed) - len(present),
        "countries": collapsed,
    }


@app.get("/api/trends/map")
def trends_map(metric: Metric = Query("export_value")):
    with get_conn() as conn:
        stops = timeline_stops(conn)
        snapshots = trend_map_snapshots(conn, stops, metric)
        limits = coverage_limits(conn)
    return {
        "source": "UN Comtrade",
        "metric": metric,
        "stops": stops,
        "snapshots": snapshots,
        "limits": limits,
    }


@app.get("/api/trends/country/{code}")
def trends_country(code: int):
    with get_conn() as conn:
        countries = country_lookup(conn)
        country = countries.get(code)
        if not country or country["is_group"]:
            raise HTTPException(status_code=404, detail="Unknown country")
        totals_by_period: dict[tuple[str, str], dict] = {}
        for row in conn.execute(
            """
            SELECT freq, period, flow_code, primary_value
            FROM trade_obs
            WHERE reporter_code = %s AND partner_code = 0 AND cmd_code = 'TOTAL'
            """,
            (code,),
        ).fetchall():
            item = totals_by_period.setdefault(
                (row["freq"], row["period"]), {"imports": None, "exports": None}
            )
            if row["flow_code"] == "X":
                item["exports"] = json_number(row["primary_value"])
            elif row["flow_code"] == "M":
                item["imports"] = json_number(row["primary_value"])
        points = []
        for stop in timeline_stops(conn):
            totals = totals_by_period.get(
                (stop["freq"], stop["period"]), {"imports": None, "exports": None}
            )
            points.append(
                {
                    "id": stop["id"],
                    "label": stop["label"],
                    "grain": stop["grain"],
                    "available": stop["available"],
                    "missing": totals["imports"] is None and totals["exports"] is None,
                    "imports": totals["imports"],
                    "exports": totals["exports"],
                }
            )
        limits = coverage_limits(conn)
    return {
        "source": "UN Comtrade",
        "country": {"code": code, "iso3": country["iso3"], "name": country["name"]},
        "points": points,
        "limits": limits,
    }


def product_trend_payload(conn, cmd_code: str, flow: str) -> dict:
    stored = {
        (row["freq"], row["period"]): row
        for row in conn.execute(
            """
            SELECT freq, period,
                   COUNT(*) AS reporter_count,
                   SUM(primary_value) AS primary_value
            FROM trade_obs
            WHERE partner_code = 0 AND flow_code = %s AND cmd_code = %s
            GROUP BY freq, period
            """,
            (flow, cmd_code),
        ).fetchall()
    }
    points = []
    for stop in timeline_stops(conn):
        row = stored.get((stop["freq"], stop["period"]))
        reporter_count = row["reporter_count"] if row else 0
        points.append(
            {
                "id": stop["id"],
                "label": stop["label"],
                "grain": stop["grain"],
                "available": stop["available"] and reporter_count > 0,
                "reporter_count": reporter_count,
                "value": json_number(row["primary_value"]) if row else None,
            }
        )
    return {"flow": flow, "points": points}


@app.get("/api/trends/product/{cmd_code}")
def trends_product(cmd_code: str, flow: Flow = Query("X")):
    with get_conn() as conn:
        stored = conn.execute(
            "SELECT 1 FROM trade_obs WHERE cmd_code = %s LIMIT 1",
            (cmd_code,),
        ).fetchone()
        if not stored:
            raise HTTPException(status_code=404, detail="HS code is not in the stored preview rows")
        product = hs_row(conn, cmd_code)
        trend = product_trend_payload(conn, cmd_code, flow)
        limits = coverage_limits(conn)
    return {
        "source": "UN Comtrade",
        "product": {
            "code": cmd_code,
            "name": product["name"] if product else cmd_code,
            "aggr_level": product["aggr_level"] if product else None,
        },
        "flow": flow,
        "points": trend["points"],
        "limits": limits,
    }


def collapse_by_iso3(features: list[dict]) -> list[dict]:
    chosen: dict[str, dict] = {}
    extras: list[dict] = []
    for item in features:
        iso3 = item.get("iso3")
        if not iso3:
            extras.append(item)
            continue
        current = chosen.get(iso3)
        if current is None:
            chosen[iso3] = item
            continue
        if current["missing"] and not item["missing"]:
            chosen[iso3] = item
        elif current["missing"] == item["missing"] and (item.get("exports") or 0) > (
            current.get("exports") or 0
        ):
            chosen[iso3] = item
    return list(chosen.values()) + extras


@app.get("/api/catalog")
def catalog(
    country_limit: int = Query(DEFAULT_PAGE),
    country_offset: int = Query(0),
    product_limit: int = Query(DEFAULT_PAGE),
    product_offset: int = Query(0),
):
    country_limit, country_offset = page_args(country_limit, country_offset)
    product_limit, product_offset = page_args(product_limit, product_offset)
    with get_conn() as conn:
        countries = conn.execute(
            """
            SELECT c.code, c.iso3, c.name
            FROM stored_reporters s
            JOIN countries c ON c.code = s.reporter_code
            WHERE c.is_group = FALSE
            ORDER BY c.name
            """
        ).fetchall()
        products = conn.execute(
            """
            SELECT s.cmd_code AS code, COALESCE(h.name, s.cmd_code) AS name,
                   COALESCE(h.aggr_level, 0) AS aggr_level
            FROM stored_hs_codes s
            LEFT JOIN hs_codes h ON h.code = s.cmd_code
            ORDER BY s.cmd_code
            """
        ).fetchall()
        country_page, country_total = page_rows(countries, country_limit, country_offset)
        product_page, product_total = page_rows(products, product_limit, product_offset)
        count = observation_count(conn)
    return {
        "source": "UN Comtrade",
        "observation_count": count,
        "countries": country_page,
        "products": product_page,
        "country_total": country_total,
        "product_total": product_total,
        "country_limit": country_limit,
        "country_offset": country_offset,
        "product_limit": product_limit,
        "product_offset": product_offset,
    }


@app.get("/api/country/{code}")
def country_detail(code: int, period: str = Query("prior_year")):
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        countries = country_lookup(conn)
        country = countries.get(code)
        if not country or country["is_group"]:
            raise HTTPException(status_code=404, detail="Unknown country")
        hs_names = hs_lookup(conn)
        totals = flow_totals(conn, spec["freq"], spec["period"], code)
        missing = totals["imports"] is None and totals["exports"] is None
        export_partners = named_partners(
            countries,
            stored_partners(conn, spec["freq"], spec["period"], code, "X", "TOTAL", 10, 0),
        )
        import_partners = named_partners(
            countries,
            stored_partners(conn, spec["freq"], spec["period"], code, "M", "TOTAL", 10, 0),
        )
        payload = {
            "source": "UN Comtrade",
            "observation_count": observation_count(conn),
            "period": spec,
            "country": {
                "code": code,
                "iso3": country["iso3"],
                "name": country["name"],
            },
            "missing": missing,
            "imports": totals["imports"],
            "exports": totals["exports"],
            "partners_available": bool(export_partners or import_partners),
            "top_export_partners": export_partners,
            "top_import_partners": import_partners,
            "top_export_products": top_products(
                conn, hs_names, spec["freq"], spec["period"], code, "X"
            ),
            "top_import_products": top_products(
                conn, hs_names, spec["freq"], spec["period"], code, "M"
            ),
            "yoy": country_yoy(conn, code),
            "notes": [
                "Figures come from stored UN Comtrade preview rows only.",
                "Top products are HS chapters stored for this reporter.",
                "Partner totals are stored only when a preview partner slice is already in Postgres.",
            ],
        }
    return payload


@app.get("/api/product/{cmd_code}")
def product_detail(
    cmd_code: str,
    period: str = Query("prior_year"),
    flow: Flow = Query("X"),
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        countries = country_lookup(conn)
        product = hs_row(conn, cmd_code)
        stored = conn.execute(
            """
            SELECT 1 FROM trade_obs
            WHERE cmd_code = %s
            LIMIT 1
            """,
            (cmd_code,),
        ).fetchone()
        if not stored:
            raise HTTPException(status_code=404, detail="HS code is not in the stored preview rows")
        reporter_rows = conn.execute(
            """
            SELECT reporter_code, primary_value
            FROM trade_obs
            WHERE freq = %s AND period = %s AND partner_code = 0
              AND flow_code = %s AND cmd_code = %s
            ORDER BY primary_value DESC NULLS LAST
            LIMIT 15
            """,
            (spec["freq"], spec["period"], flow, cmd_code),
        ).fetchall()
        reporters = []
        for row in reporter_rows:
            country = countries.get(row["reporter_code"])
            if not country or country["is_group"]:
                continue
            reporters.append(
                {
                    "code": row["reporter_code"],
                    "iso3": country["iso3"],
                    "name": country["name"],
                    "value": json_number(row["primary_value"]),
                }
            )
        partner_rows = conn.execute(
            """
            SELECT t.partner_code, SUM(t.primary_value) AS primary_value
            FROM trade_obs t
            JOIN countries c ON c.code = t.partner_code
            WHERE t.freq = %s AND t.period = %s AND t.partner_code <> 0
              AND t.flow_code = %s AND t.cmd_code = %s
              AND c.is_group = FALSE
            GROUP BY t.partner_code
            ORDER BY SUM(t.primary_value) DESC NULLS LAST, t.partner_code
            LIMIT 15
            """,
            (spec["freq"], spec["period"], flow, cmd_code),
        ).fetchall()
        partners = named_partners(countries, partner_rows)
        partner_scope = cmd_code
        if not partners and cmd_code != "TOTAL":
            total_rows = conn.execute(
                """
                SELECT t.partner_code, SUM(t.primary_value) AS primary_value
                FROM trade_obs t
                JOIN countries c ON c.code = t.partner_code
                WHERE t.freq = %s AND t.period = %s AND t.partner_code <> 0
                  AND t.flow_code = %s AND t.cmd_code = 'TOTAL'
                  AND c.is_group = FALSE
                GROUP BY t.partner_code
                ORDER BY SUM(t.primary_value) DESC NULLS LAST, t.partner_code
                LIMIT 15
                """,
                (spec["freq"], spec["period"], flow),
            ).fetchall()
            partners = named_partners(countries, total_rows)
            if partners:
                partner_scope = "TOTAL"
        payload = {
            "source": "UN Comtrade",
            "observation_count": observation_count(conn),
            "period": spec,
            "flow": flow,
            "product": {
                "code": cmd_code,
                "name": product["name"] if product else cmd_code,
                "aggr_level": product["aggr_level"] if product else None,
            },
            "missing": not reporters,
            "top_reporters": reporters,
            "partners_available": bool(partners),
            "partner_scope": partner_scope,
            "top_partners": partners,
            "yoy": product_yoy(conn, countries, cmd_code, flow, limit, offset),
            "notes": [
                "Figures come from stored UN Comtrade preview rows only.",
                "HS6 rows exist only for the stored export-volume basket.",
                "Partner rows in this store are TOTAL trade, not HS product partners.",
            ],
        }
    return payload


@app.get("/api/bilateral")
def bilateral(
    reporter: int,
    period: str = Query("prior_year"),
    flow: Flow = Query("X"),
    limit: int = Query(MAX_PAGE),
    offset: int = Query(0),
):
    limit, offset = page_args(limit, offset)
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        countries = country_lookup(conn)
        if reporter not in countries:
            raise HTTPException(status_code=404, detail="Unknown reporter")
        rows = stored_partners(
            conn, spec["freq"], spec["period"], reporter, flow, "TOTAL", limit, offset
        )
        partners = named_partners(countries, rows)
        total = stored_partner_count(conn, spec["freq"], spec["period"], reporter, flow, "TOTAL")
        page = partners
        slice_row = conn.execute(
            """
            SELECT row_count, truncated FROM slice_index
            WHERE freq = %s AND period = %s AND slice_key = %s
            """,
            (spec["freq"], spec["period"], f"partners_{reporter}_{flow}"),
        ).fetchone()
    return {
        "source": "UN Comtrade",
        "period": spec,
        "reporter": {
            "code": reporter,
            "name": countries[reporter]["name"],
            "iso3": countries[reporter]["iso3"],
        },
        "flow": flow,
        "truncated": bool(slice_row and slice_row["truncated"]),
        "partners": page,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/balance")
def partner_balance(
    reporter: int,
    period: str = Query("prior_year"),
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    limit, offset = page_args(limit, offset)
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        countries = country_lookup(conn)
        country = named_country(countries, reporter)
        if not country:
            raise HTTPException(status_code=404, detail="Unknown reporter")
        status = partner_slice_status(conn, spec["freq"], spec["period"], reporter)
        if status["available"]:
            page, total = partner_balance_rows(
                conn, countries, spec["freq"], spec["period"], reporter, limit, offset
            )
        else:
            page, total = [], 0
    return {
        "source": "UN Comtrade",
        "period": spec,
        "reporter": {
            "code": reporter,
            "name": country["name"],
            "iso3": country["iso3"],
        },
        "available": status["available"],
        "truncated": status["truncated"],
        "message": status["message"],
        "partners": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "notes": [
            "Balance is stored TOTAL exports minus stored TOTAL imports for each partner.",
            "The ranking uses partner rows already in Postgres. It does not call Comtrade.",
        ],
    }


@app.get("/api/top-partners")
def top_partners(
    period: str = Query("prior_year"),
    limit: int = Query(DEFAULT_PAGE),
    offset: int = Query(0),
):
    limit, offset = page_args(limit, offset)
    with get_conn() as conn:
        spec = resolve_period(conn, period)
        countries = country_lookup(conn)
        reporters = top_partner_rows(conn, countries, spec["freq"], spec["period"])
        available = bool(reporters)
        page, total = page_rows(reporters, limit, offset)
    return {
        "source": "UN Comtrade",
        "period": spec,
        "available": available,
        "message": None
        if available
        else "No stored partner slices for this period.",
        "reporters": page,
        "total": total,
        "limit": limit,
        "offset": offset,
        "notes": [
            "Each reporter is listed only when partner rows are stored for that period.",
            "The top partner is the country with the largest stored TOTAL exports plus imports.",
        ],
    }


def resolved_build_file(full_path: str) -> str | None:
    build_root = os.path.realpath(DIST)
    requested = os.path.realpath(os.path.join(build_root, full_path))
    try:
        inside = os.path.commonpath([build_root, requested]) == build_root
    except ValueError:
        inside = False
    if not inside or not os.path.isfile(requested):
        return None
    return requested


if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        candidate = resolved_build_file(full_path) if full_path else None
        if candidate:
            return FileResponse(candidate)
        return FileResponse(os.path.join(DIST, "index.html"))
