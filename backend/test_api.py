import os

from fastapi.testclient import TestClient

from app import DIST, app, resolved_build_file
from comtrade import parse_obs

client = TestClient(app)


def stored_count():
    return client.get("/api/meta").json()["observation_count"]


def meta_aliases():
    body = client.get("/api/meta").json()
    return body, body["aliases"]


def test_meta_names_source_and_period_aliases():
    body, aliases = meta_aliases()
    assert body["source"] == "UN Comtrade"
    assert aliases["prior_month"]["freq"] == "M"
    assert aliases["prior_year"]["freq"] == "A"
    ids = {row["id"] for row in body["periods"]}
    assert aliases["prior_month"]["id"] in ids
    assert aliases["prior_year"]["id"] in ids
    assert all("kind" not in row or row.get("kind") is None for row in body["periods"])


def test_prior_year_map_has_export_values_and_missing_countries():
    response = client.get("/api/map", params={"period": "prior_year", "metric": "export_value"})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    present = [row for row in body["countries"] if not row["missing"]]
    missing = [row for row in body["countries"] if row["missing"]]
    assert present
    assert missing
    usa_rows = [row for row in body["countries"] if row["iso3"] == "USA"]
    assert len(usa_rows) == 1
    usa = usa_rows[0]
    assert usa["missing"] is False
    assert usa["exports"] is None or float(usa["exports"]) > 0


def test_period_filter_changes_coverage():
    month = client.get("/api/map", params={"period": "prior_month", "metric": "export_value"}).json()
    year = client.get("/api/map", params={"period": "prior_year", "metric": "export_value"}).json()
    assert month["period"]["kind"] == "prior_month"
    assert year["period"]["kind"] == "prior_year"
    assert month["present_count"] != year["present_count"] or month["period"]["period"] != year["period"]["period"]


def test_heatmap_metrics_return_values():
    for metric in ("export_volume", "top_export", "top_import"):
        body = client.get("/api/map", params={"period": "prior_year", "metric": metric}).json()
        present = [row for row in body["countries"] if not row["missing"] and row["value"] is not None]
        assert present, metric


def test_bilateral_partners_for_usa_reads_stored_rows():
    before = stored_count()
    response = client.get(
        "/api/bilateral",
        params={"reporter": 842, "period": "prior_year", "flow": "X"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["partners"]
    assert stored_count() == before


def test_balance_ranks_usa_partners_by_exports_minus_imports():
    before = stored_count()
    response = client.get("/api/balance", params={"reporter": 842, "period": "prior_year"})
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["message"] is None
    partners = body["partners"]
    assert partners
    balances = [float(row["balance"]) for row in partners]
    assert balances == sorted(balances, reverse=True)
    assert float(partners[0]["balance"]) == float(partners[0]["exports"]) - float(partners[0]["imports"])
    assert body["limit"] == 50
    assert body["total"] >= len(partners)
    page = client.get(
        "/api/balance",
        params={"reporter": 842, "period": "prior_year", "limit": 5, "offset": 0},
    ).json()
    assert len(page["partners"]) == 5
    assert page["total"] == body["total"]
    missing = client.get("/api/balance", params={"reporter": 842, "period": "prior_month"})
    assert missing.status_code == 200
    missing_body = missing.json()
    assert missing_body["available"] is False
    assert missing_body["partners"] == []
    assert missing_body["message"] == "No stored partner slice for this reporter and period."
    assert stored_count() == before


def test_top_partners_lists_reporters_with_stored_partner_rows():
    before = stored_count()
    year = client.get("/api/top-partners", params={"period": "prior_year"})
    assert year.status_code == 200
    year_body = year.json()
    assert year_body["available"] is True
    names = {row["reporter_name"] for row in year_body["reporters"]}
    assert "USA" in names
    assert "China" in names
    for row in year_body["reporters"]:
        assert float(row["total_trade"]) == float(row["exports"]) + float(row["imports"])
        assert row["partner_name"]
    month = client.get("/api/top-partners", params={"period": "prior_month"})
    assert month.status_code == 200
    month_body = month.json()
    aliases = client.get("/api/meta").json()["aliases"]
    assert aliases["prior_month"]["period"] == "202509"
    assert aliases["prior_month"]["label"] == "September 2025"
    assert month_body["available"] is False
    assert month_body["reporters"] == []
    assert month_body["message"] == "No stored partner slices for this period."
    empty = client.get("/api/top-partners", params={"period": "M:202610"})
    assert empty.status_code == 200
    empty_body = empty.json()
    assert empty_body["available"] is False
    assert empty_body["reporters"] == []
    assert empty_body["message"] == "No stored partner slices for this period."
    assert stored_count() == before


def test_country_detail_usa_uses_stored_totals():
    before = stored_count()
    response = client.get("/api/country/842", params={"period": "prior_year"})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["country"]["iso3"] == "USA"
    assert body["missing"] is False
    assert float(body["exports"]) > 0
    assert float(body["imports"]) > 0
    assert body["top_export_products"]
    assert body["top_import_products"]
    assert stored_count() == before


def test_country_detail_switzerland_has_stored_period_comparison():
    response = client.get("/api/country/757", params={"period": "prior_month"})
    assert response.status_code == 200
    body = response.json()
    assert body["country"]["name"] == "Switzerland"
    assert body["missing"] is False
    assert body["top_export_products"]
    if body["yoy"]["available"]:
        assert float(body["yoy"]["prior_month"]["exports"]) > 0
        assert float(body["yoy"]["prior_year"]["exports"]) > 0


def test_product_detail_chapter_has_reporters_and_no_hs_partners():
    before = stored_count()
    response = client.get("/api/product/27", params={"period": "prior_year", "flow": "X"})
    assert response.status_code == 200
    body = response.json()
    assert body["product"]["code"] == "27"
    assert body["top_reporters"]
    assert float(body["top_reporters"][0]["value"]) >= float(body["top_reporters"][-1]["value"])
    if body["top_partners"]:
        assert body["partners_available"] is True
        assert body["partner_scope"] in {body["product"]["code"], "TOTAL"}
    else:
        assert body["partners_available"] is False
    assert stored_count() == before


def test_product_detail_unknown_hs_is_missing():
    response = client.get("/api/product/999999", params={"period": "prior_year", "flow": "X"})
    assert response.status_code == 404


def test_timeline_marks_stored_and_missing_periods():
    _, aliases = meta_aliases()
    response = client.get("/api/timeline")
    assert response.status_code == 200
    body = response.json()
    assert body["observation_count"] == stored_count()
    available = [stop for stop in body["stops"] if stop["available"]]
    missing = [stop for stop in body["stops"] if not stop["available"]]
    ids = {stop["id"] for stop in available}
    assert aliases["prior_year"]["id"] in ids
    assert aliases["prior_month"]["id"] in ids
    assert missing


def test_missing_period_map_does_not_error():
    before = stored_count()
    response = client.get("/api/map", params={"period": "M:202610", "metric": "export_value"})
    assert response.status_code == 200
    body = response.json()
    assert body["period"]["available"] is False
    assert body["present_count"] == 0
    assert body["missing_count"] > 0
    country = client.get("/api/country/842", params={"period": "A:2024"})
    assert country.status_code == 200
    assert country.json()["missing"] is True
    product = client.get("/api/product/27", params={"period": "M:202501", "flow": "X"})
    assert product.status_code == 200
    assert product.json()["missing"] is True
    assert stored_count() == before


def test_products_index_reports_preview_hs_limits():
    response = client.get("/api/products")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["products"]
    assert body["limit"] == 50
    assert body["total"] >= len(body["products"])
    assert body["limits"]["preview_cap"] == 500
    assert body["limits"]["stored_hs6_codes"] == 10
    assert body["limits"]["catalog_hs6_codes"] > body["limits"]["stored_hs6_codes"]
    assert body["limits"]["full_hs6_available"] is False
    assert body["limits"]["observation_count"] == stored_count()


def test_product_breakdown_returns_stored_hs6_children():
    before = stored_count()
    response = client.get(
        "/api/products/27/breakdown",
        params={"period": "prior_year", "flow": "X"},
    )
    assert response.status_code == 200
    body = response.json()
    codes = {row["code"] for row in body["children"]}
    assert "270900" in codes
    assert body["limits"]["full_hs6_available"] is False
    detail = client.get("/api/products/27", params={"period": "prior_year", "flow": "X"}).json()
    assert detail["top_reporters"]
    assert detail["breakdown"]
    assert detail["trend"]["points"]
    assert stored_count() == before


def test_trend_endpoints_cover_stored_periods_without_writing():
    before = stored_count()
    _, aliases = meta_aliases()
    mapped = client.get("/api/trends/map", params={"metric": "export_value"})
    assert mapped.status_code == 200
    body = mapped.json()
    assert aliases["prior_year"]["id"] in body["snapshots"]
    assert aliases["prior_month"]["id"] in body["snapshots"]
    assert body["snapshots"][aliases["prior_year"]["id"]]["present_count"] > 0
    country = client.get("/api/trends/country/757").json()
    available = [point for point in country["points"] if point["available"] and not point["missing"]]
    assert {point["id"] for point in available} >= {
        aliases["prior_year"]["id"],
        aliases["prior_month"]["id"],
    }
    product = client.get("/api/trends/product/27", params={"flow": "X"}).json()
    stored_points = [point for point in product["points"] if point["available"]]
    assert stored_points
    missing = client.get("/api/trends/country/842").json()
    october = next(point for point in missing["points"] if point["id"] == "M:202610")
    assert october["available"] is False
    assert october["missing"] is True
    assert stored_count() == before


def test_build_file_stays_inside_dist():
    asset = os.path.join(DIST, "countries.geojson")
    assert resolved_build_file("countries.geojson") == os.path.realpath(asset)
    outside = os.path.realpath(os.path.join(DIST, "..", "..", "backend", "app.py"))
    assert resolved_build_file("../backend/app.py") is None
    assert resolved_build_file(outside) is None
    page = client.get("/countries.geojson")
    assert page.status_code == 200
    assert page.content[:1] in (b"{", b"[")
    escaped = client.get("/../backend/app.py")
    assert escaped.status_code == 200
    assert b"World trade map" in escaped.content
    assert b"def spa(" not in escaped.content


def test_parse_obs_keeps_classification_code():
    parsed = parse_obs(
        {
            "freqCode": "A",
            "period": "2025",
            "reporterCode": "842",
            "partnerCode": "0",
            "flowCode": "X",
            "cmdCode": "TOTAL",
            "primaryValue": "1",
            "qty": None,
            "netWgt": None,
            "classificationCode": "H6",
        }
    )
    assert parsed is not None
    assert parsed[-1] == "H6"
    assert str(parsed[6]) == "1"


def test_parse_obs_rejects_invalid_and_non_finite_rows():
    good = {
        "freqCode": "A",
        "period": "2025",
        "reporterCode": "842",
        "partnerCode": "0",
        "flowCode": "X",
        "cmdCode": "TOTAL",
        "primaryValue": "1234567890123456.7",
        "qty": None,
        "netWgt": None,
    }
    parsed = parse_obs(good)
    assert parsed is not None
    assert str(parsed[6]) == "1234567890123456.7"
    assert parse_obs({**good, "freqCode": "BOGUS"}) is None
    assert parse_obs({**good, "period": "NOT_A_PERIOD"}) is None
    assert parse_obs({**good, "partnerCode": "-99"}) is None
    assert parse_obs({**good, "primaryValue": "NaN"}) is None
    assert parse_obs({**good, "primaryValue": "N/A"}) is None


def test_meta_observation_count_matches_trade_obs():
    from db import get_conn

    body = client.get("/api/meta").json()
    with get_conn() as conn:
        counted = conn.execute("SELECT COUNT(*) AS n FROM trade_obs").fetchone()["n"]
    assert body["observation_count"] == counted
    with get_conn() as conn:
        for row in body["periods"]:
            stored_total = conn.execute(
                """
                SELECT COUNT(DISTINCT reporter_code) AS n
                FROM trade_obs
                WHERE freq = %s AND period = %s AND partner_code = 0 AND cmd_code = 'TOTAL'
                """,
                (row["freq"], row["period"]),
            ).fetchone()["n"]
            assert row["reporter_count"] == stored_total
    aliases = body["aliases"]
    year = next(item for item in body["periods"] if item["id"] == aliases["prior_year"]["id"])
    month = next(item for item in body["periods"] if item["id"] == aliases["prior_month"]["id"])
    assert year["reporter_count"] == aliases["prior_year"]["reporter_count"]
    assert month["reporter_count"] == aliases["prior_month"]["reporter_count"]


def test_catalog_pages_countries_and_products_separately():
    response = client.get(
        "/api/catalog",
        params={
            "country_limit": 5,
            "country_offset": 0,
            "product_limit": 5,
            "product_offset": 0,
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["countries"]) <= 5
    assert len(body["products"]) <= 5
    assert body["country_total"] >= len(body["countries"])
    assert body["product_total"] >= len(body["products"])
    later = client.get(
        "/api/catalog",
        params={
            "country_limit": 5,
            "country_offset": 110,
            "product_limit": 5,
            "product_offset": 0,
        },
    ).json()
    assert later["products"]
    assert later["country_offset"] == 110
    assert later["product_offset"] == 0
