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


def test_bilateral_partners_for_usa():
    response = client.get(
        "/api/bilateral",
        params={"reporter": 842, "period": "prior_year", "flow": "X"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "UN Comtrade"
    assert body["partners"]
    assert body["partners"][0]["value"] >= body["partners"][-1]["value"]
