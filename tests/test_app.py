import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import requests
import streamlit as st
from fastapi.testclient import TestClient
from shapely.geometry import Point
from streamlit.testing.v1 import AppTest

from denguewatch import api

APP_FILE = Path(__file__).parents[1] / "src" / "denguewatch" / "app.py"


class ResponseLikeRequests:
    def __init__(self, test_response):
        self.status_code = test_response.status_code
        self.data = test_response.json()

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        return self.data


def write_fake_week(folder):
    folder.mkdir()
    summary = {"latest_data_year": 2026, "latest_data_week": 47, "latest_data_week_start": "2026-11-22",
               "sites_period": "2026_W47"}
    (folder / "summary.json").write_text(json.dumps(summary))

    forecasts = pd.DataFrame({"district": ["Gombak", "Sepang"] * 2, "weeks_ahead": [2, 2, 4, 4]})
    forecasts["target_year"] = 2026
    forecasts["target_week"] = [49, 49, 51, 51]
    forecasts["target_week_start"] = ["2026-12-06", "2026-12-06", "2026-12-20", "2026-12-20"]
    forecasts["forecast_cases"] = [146.0, 40.0, 143.0, 41.0]
    forecasts["average_last_4_weeks"] = [127.0, 38.0, 127.0, 38.0]
    forecasts["high_from"] = [123.0, 44.0, 123.0, 44.0]
    forecasts["very_high_from"] = [172.0, 64.0, 172.0, 64.0]
    forecasts["risk_level"] = ["high", "normal", "high", "normal"]
    forecasts.to_csv(folder / "forecasts.csv", index=False)

    pd.DataFrame({
        "district": ["Gombak", "Gombak"],
        "feature": ["rainfall_last_4_weeks_mm", "target_week_of_year"],
        "log_effect": [0.05, -0.02],
        "weeks_ahead": [2, 2],
        "effect_pct": [4.7, -1.2],
        "reason": ["rainfall in the last 4 weeks", "time of year"],
    }).to_csv(folder / "reasons.csv", index=False)

    pd.DataFrame({
        "rank": [1, 2],
        "site_id": ["S0001", "S0002"],
        "district": ["Gombak", "Gombak"],
        "risk_score": [88.5, 70.0],
        "area_ha": [10.7, 2.7],
        "population_within_1km": [9801.0, 9072.7],
        "reasons": ["about 9,801 people live within 1 km", "90% of the site is still bare earth"],
        "latitude": [3.3, 3.2],
        "longitude": [101.5, 101.6],
    }).to_csv(folder / "site_scores.csv", index=False)
    (folder / "report_en.md").write_text("# Weekly report\n\nGombak is high risk.\n")


@pytest.fixture
def app(tmp_path, monkeypatch):
    write_fake_week(tmp_path / "2026_W47")
    sites_folder = tmp_path / "construction_sites"
    sites_folder.mkdir()
    gpd.GeoDataFrame({"site_id": ["S0001", "S0002"]},
                     geometry=[Point(101.5, 3.3).buffer(0.001), Point(101.6, 3.2).buffer(0.001)],
                     crs=4326).to_file(sites_folder / "2026_W47.geojson", driver="GeoJSON")
    districts_file = tmp_path / "districts.geojson"
    gpd.GeoDataFrame({"district": ["Gombak", "Sepang"]},
                     geometry=[Point(101.6, 3.3).buffer(0.1), Point(101.7, 2.8).buffer(0.1)],
                     crs=4326).to_file(districts_file, driver="GeoJSON")
    monkeypatch.setattr(api, "OUTPUTS_DIR", tmp_path)
    monkeypatch.setattr(api, "DISTRICTS_GEOJSON", districts_file)
    monkeypatch.setattr(api, "SITES_DIR", sites_folder)

    api_client = TestClient(api.app)

    def get_from_test_api(url, params=None, timeout=None):
        return ResponseLikeRequests(api_client.get(url.replace("http://localhost:8000", ""), params=params))

    monkeypatch.setattr(requests, "get", get_from_test_api)
    st.cache_data.clear()
    return AppTest.from_file(str(APP_FILE), default_timeout=30)


def test_app_shows_forecasts_reasons_and_sites(app):
    app.run()
    assert not app.exception
    assert "Forecast for week 49 of 2026" in app.caption[0].value
    page_text = " ".join(element.value for element in app.markdown)
    assert "**Gombak**: high risk" in page_text
    assert "rainfall in the last 4 weeks: up 4.7%" in page_text
    assert "time of year: down 1.2%" in page_text
    assert list(app.dataframe[1].value["Site"]) == ["S0001", "S0002"]


def test_switching_to_4_weeks_ahead(app):
    app.run()
    app.sidebar.radio[0].set_value(4).run()
    assert not app.exception
    assert "Forecast for week 51 of 2026" in app.caption[0].value


def test_district_without_sites(app):
    app.run()
    app.selectbox[0].set_value("Sepang").run()
    page_text = " ".join(element.value for element in app.markdown)
    assert "No newly cleared sites" in page_text


def test_report_in_english_and_missing_malay_report(app):
    app.run()
    page_text = " ".join(element.value for element in app.markdown)
    assert "Gombak is high risk." in page_text
    app.radio[0].set_value("ms").run()
    assert not app.exception
    page_text = " ".join(element.value for element in app.markdown)
    assert "There is no report for this week yet." in page_text


def test_message_when_api_is_not_running(app, monkeypatch):
    def api_not_running(url, params=None, timeout=None):
        raise requests.ConnectionError

    monkeypatch.setattr(requests, "get", api_not_running)
    app.run()
    assert "Cannot reach the API" in app.error[0].value
