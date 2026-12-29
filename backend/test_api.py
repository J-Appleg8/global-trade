from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_meta_names_source_and_periods():
    response = client.get("/api/meta")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    kinds = {row["kind"] for row in body["periods"]}
    assert kinds == {"prior_month", "prior_year"}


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
    assert usa["exports"] is None or usa["exports"] > 0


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


def stored_count():
    return client.get("/api/meta").json()["observation_count"]


def test_bilateral_partners_for_usa():
    before = stored_count()
    response = client.get(
        "/api/bilateral",
        params={"reporter": 842, "period": "prior_year", "flow": "X"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["partners"]
    assert body["partners"][0]["value"] >= body["partners"][-1]["value"]
    assert stored_count() == before == 25869


def test_country_detail_usa_uses_stored_partners_and_chapters():
    before = stored_count()
    response = client.get("/api/country/842", params={"period": "prior_year"})
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["country"]["iso3"] == "USA"
    assert body["missing"] is False
    assert body["exports"] > 0
    assert body["imports"] > 0
    assert body["top_export_partners"]
    assert body["top_import_partners"]
    assert body["top_export_products"]
    assert body["top_import_products"]
    assert body["yoy"]["available"] is False
    assert stored_count() == before == 25869


def test_country_detail_switzerland_has_stored_period_comparison():
    response = client.get("/api/country/757", params={"period": "prior_month"})
    assert response.status_code == 200
    body = response.json()
    assert body["country"]["name"] == "Switzerland"
    assert body["missing"] is False
    assert body["partners_available"] is False
    assert body["top_export_products"]
    assert body["yoy"]["available"] is True
    assert body["yoy"]["prior_month"]["exports"] > 0
    assert body["yoy"]["prior_year"]["exports"] > 0


def test_product_detail_chapter_has_reporters_and_no_hs_partners():
    before = stored_count()
    response = client.get("/api/product/27", params={"period": "prior_year", "flow": "X"})
    assert response.status_code == 200
    body = response.json()
    assert body["product"]["code"] == "27"
    assert body["top_reporters"]
    assert body["top_reporters"][0]["value"] >= body["top_reporters"][-1]["value"]
    assert body["partners_available"] is False
    assert body["top_partners"] == []
    assert body["yoy"]["available"] is True
    assert body["yoy"]["reporters"][0]["name"] == "Switzerland"
    assert stored_count() == before == 25869


def test_product_detail_unknown_hs_is_missing():
    response = client.get("/api/product/999999", params={"period": "prior_year", "flow": "X"})
    assert response.status_code == 404


def test_timeline_marks_stored_and_missing_periods():
    response = client.get("/api/timeline")
    assert response.status_code == 200
    body = response.json()
    assert body["observation_count"] == 25869
    available = [stop for stop in body["stops"] if stop["available"]]
    missing = [stop for stop in body["stops"] if not stop["available"]]
    ids = {stop["id"] for stop in available}
    assert "A:2025" in ids
    assert "M:202611" in ids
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
    assert stored_count() == before == 25869


def test_products_index_reports_preview_hs_limits():
    response = client.get("/api/products")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["products"]
    assert body["limits"]["preview_cap"] == 500
    assert body["limits"]["stored_hs6_codes"] == 10
    assert body["limits"]["catalog_hs6_codes"] > body["limits"]["stored_hs6_codes"]
    assert body["limits"]["full_hs6_available"] is False
    assert body["limits"]["observation_count"] == 25869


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
    assert stored_count() == before == 25869


def test_trend_endpoints_cover_stored_periods_without_writing():
    before = stored_count()
    mapped = client.get("/api/trends/map", params={"metric": "export_value"})
    assert mapped.status_code == 200
    body = mapped.json()
    assert "A:2025" in body["snapshots"]
    assert "M:202611" in body["snapshots"]
    assert body["snapshots"]["A:2025"]["present_count"] > 0
    country = client.get("/api/trends/country/757").json()
    available = [point for point in country["points"] if point["available"] and not point["missing"]]
    assert {point["id"] for point in available} >= {"A:2025", "M:202611"}
    product = client.get("/api/trends/product/27", params={"flow": "X"}).json()
    stored_points = [point for point in product["points"] if point["available"]]
    assert stored_points
    missing = client.get("/api/trends/country/842").json()
    october = next(point for point in missing["points"] if point["id"] == "M:202610")
    assert october["available"] is False
    assert october["missing"] is True
    assert stored_count() == before == 25869
