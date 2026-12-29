import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from comtrade import preview
from db import apply_schema, get_conn
from ingest import VOLUME_HS6, upsert_obs, mark_slice

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIST = os.path.join(ROOT, "frontend", "dist")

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


@app.on_event("startup")
def startup():
    apply_schema()


def period_row(conn, kind: str) -> dict:
    row = conn.execute("SELECT * FROM periods WHERE kind = %s", (kind,)).fetchone()
    if not row:
        raise HTTPException(status_code=503, detail="Trade slices are not loaded yet")
    return row


def country_lookup(conn) -> dict[int, dict]:
    rows = conn.execute(
        "SELECT code, iso2, iso3, name, is_group FROM countries"
    ).fetchall()
    return {row["code"]: row for row in rows}


def hs_lookup(conn) -> dict[str, str]:
    rows = conn.execute("SELECT code, name FROM hs_codes").fetchall()
    return {row["code"]: row["name"] for row in rows}


@app.get("/api/meta")
def meta():
    with get_conn() as conn:
        periods = conn.execute(
            "SELECT kind, freq, period, label, reporter_count FROM periods ORDER BY kind"
        ).fetchall()
        totals = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()
        truncated = conn.execute(
            "SELECT COUNT(*) AS n FROM slice_index WHERE truncated"
        ).fetchone()
    return {
        "source": "UN Comtrade",
        "preview_cap": 500,
        "observation_count": totals["n"] if totals else 0,
        "truncated_slices": truncated["n"] if truncated else 0,
        "periods": periods,
        "volume_products": VOLUME_HS6,
        "notes": [
            "Preview calls return at most 500 rows and need no API key.",
            "A latest calendar month can have few reporters because Comtrade publication lags.",
            "Export volume is net weight of a stored HS6 bulk-product basket, not total tonnage.",
            "Countries with no published reporter row are shown as missing.",
        ],
    }


@app.get("/api/map")
def world_map(
    period: PeriodKind = Query("prior_year"),
    metric: Metric = Query("export_value"),
):
    with get_conn() as conn:
        spec = period_row(conn, period)
        countries = country_lookup(conn)
        hs_names = hs_lookup(conn)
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
                item["exports"] = row["primary_value"]
            elif row["flow_code"] == "M":
                item["imports"] = row["primary_value"]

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
                    "value": row["net_wgt"],
                    "display": row["net_wgt"],
                    "product_code": None,
                    "product_name": None,
                }
        else:
            flow = "X" if metric == "top_export" else "M"
            rows = conn.execute(
                """
                SELECT DISTINCT ON (reporter_code)
                  reporter_code, cmd_code, primary_value
                FROM trade_obs
                WHERE freq = %s AND period = %s AND partner_code = 0
                  AND flow_code = %s AND cmd_code <> 'TOTAL'
                  AND char_length(cmd_code) = 2
                ORDER BY reporter_code, primary_value DESC NULLS LAST
                """,
                (freq, per, flow),
            ).fetchall()
            for row in rows:
                metric_values[row["reporter_code"]] = {
                    "value": row["primary_value"],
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


def ensure_partners(conn, freq: str, period: str, reporter: int, flow: str):
    slice_key = f"partners_{reporter}_{flow}"
    existing = conn.execute(
        """
        SELECT row_count FROM slice_index
        WHERE freq = %s AND period = %s AND slice_key = %s
        """,
        (freq, period, slice_key),
    ).fetchone()
    if existing:
        return
    rows = preview(
        freq,
        reporterCode=reporter,
        period=period,
        cmdCode="TOTAL",
        flowCode=flow,
    )
    stored = upsert_obs(conn, rows)
    mark_slice(conn, freq, period, slice_key, stored)


@app.get("/api/bilateral")
def bilateral(
    reporter: int,
    period: PeriodKind = Query("prior_year"),
    flow: Flow = Query("X"),
):
    with get_conn() as conn:
        spec = period_row(conn, period)
        countries = country_lookup(conn)
        if reporter not in countries:
            raise HTTPException(status_code=404, detail="Unknown reporter")
        ensure_partners(conn, spec["freq"], spec["period"], reporter, flow)
        rows = conn.execute(
            """
            SELECT partner_code, primary_value
            FROM trade_obs
            WHERE freq = %s AND period = %s AND reporter_code = %s
              AND flow_code = %s AND cmd_code = 'TOTAL' AND partner_code <> 0
            """,
            (spec["freq"], spec["period"], reporter, flow),
        ).fetchall()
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
                    "value": row["primary_value"],
                }
            )
        partners.sort(key=lambda item: item["value"] or 0, reverse=True)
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
        "partners": partners,
    }


if os.path.isdir(DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(DIST, "assets")), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        candidate = os.path.join(DIST, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(DIST, "index.html"))
