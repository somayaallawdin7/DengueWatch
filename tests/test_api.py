import json

import geopandas as gpd
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point

from denguewatch import api


@pytest.fixture
def client(tmp_path, monkeypatch):
    sites_folder = tmp_path / "construction_sites"
    sites_folder.mkdir()
    gpd.GeoDataFrame({"site_id": ["S0001", "S0002", "S0003"]},
                     geometry=[Point(101.6, 3.2), Point(101.5, 3.3), Point(101.7, 2.8)],
                     crs=4326).to_file(sites_folder / "2026_W47.geojson", driver="GeoJSON")
    for week in ["2026_W43", "2026_W47"]:
        folder = tmp_path / week
        folder.mkdir()
        summary = {"latest_data_week": int(week[-2:]), "sites_period": "2026_W47"}
        (folder / "summary.json").write_text(json.dumps(summary))
        pd.DataFrame({
            "district": ["Gombak", "Gombak", "Sepang", "Sepang"],
            "weeks_ahead": [2, 4, 2, 4],
            "forecast_cases": [146.0, 150.0, 40.0, None],
            "risk_level": ["high", "high", "normal", "normal"],
        }).to_csv(folder / "forecasts.csv", index=False)
        pd.DataFrame({
            "district": ["Gombak"] * 3,
            "feature": ["rainfall_last_4_weeks_mm", "target_week_of_year", "district"],
            "log_effect": [0.05, -0.02, 0.01],
            "weeks_ahead": [2, 2, 2],
            "effect_pct": [5.1, -2.0, 1.0],
            "reason": ["rainfall in the last 4 weeks", "time of year", "usual pattern in this district"],
        }).to_csv(folder / "reasons.csv", index=False)
        pd.DataFrame({
            "rank": [2, 1, 3],
            "site_id": ["S0002", "S0001", "S0003"],
            "district": ["Gombak", "Gombak", "Sepang"],
            "risk_score": [70.0, 90.0, 50.0],
        }).to_csv(folder / "site_scores.csv", index=False)
    (tmp_path / "2026_W47" / "report_ms.md").write_text("# Tinjauan denggi mingguan\n")
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(api, "SITES_DIR", sites_folder)
    return TestClient(api.app)


def test_latest_week_is_used_when_none_is_given(client):
    assert client.get("/weeks").json() == ["2026_W43", "2026_W47"]
    assert client.get("/summary").json()["week"] == "2026_W47"
    assert client.get("/summary", params={"week": "2026_W43"}).json()["week"] == "2026_W43"


def test_unknown_week_gives_404(client):
    assert client.get("/forecasts", params={"week": "2019_W01"}).status_code == 404
    assert client.get("/forecasts", params={"week": "../../secrets"}).status_code == 404


def test_forecasts_can_be_filtered_and_missing_values_become_null(client):
    forecasts = client.get("/forecasts", params={"weeks_ahead": 4}).json()
    assert [forecast["district"] for forecast in forecasts] == ["Gombak", "Sepang"]
    assert forecasts[1]["forecast_cases"] is None


def test_reasons_are_limited_per_forecast(client):
    reasons = client.get("/reasons", params={"district": "Gombak", "limit": 2}).json()
    assert [reason["reason"] for reason in reasons] == ["rainfall in the last 4 weeks", "time of year"]
    assert "log_effect" not in reasons[0]


def test_sites_come_back_in_rank_order_with_their_shapes(client):
    sites = client.get("/sites", params={"district": "Gombak"}).json()
    assert sites["type"] == "FeatureCollection"
    assert [site["properties"]["site_id"] for site in sites["features"]] == ["S0001", "S0002"]
    assert sites["features"][0]["geometry"]["coordinates"] == [101.6, 3.2]


def test_report_by_language(client):
    report = client.get("/report", params={"language": "ms"}).json()
    assert report == {"week": "2026_W47", "language": "ms", "text": "# Tinjauan denggi mingguan\n"}
    assert client.get("/report", params={"language": "en"}).status_code == 404
    assert client.get("/report", params={"language": "fr"}).status_code == 404


def test_districts_come_back_as_geojson(client, tmp_path, monkeypatch):
    districts_file = tmp_path / "districts.geojson"
    gpd.GeoDataFrame({"district": ["Gombak"]}, geometry=[Point(101.6, 3.3).buffer(0.1)], crs=4326).to_file(
        districts_file, driver="GeoJSON")
    monkeypatch.setattr(api, "DISTRICTS_GEOJSON", districts_file)
    districts = client.get("/districts").json()
    assert districts["features"][0]["properties"]["district"] == "Gombak"


def test_no_results_yet_gives_404(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)
    assert TestClient(api.app).get("/summary").status_code == 404
