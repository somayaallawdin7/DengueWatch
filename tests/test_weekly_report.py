import json
from string import Formatter

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from denguewatch.weekly_report import TEXT_FILE, weekly_report, write_reports


def placeholders(sentence):
    return {name for literal, name, spec, conversion in Formatter().parse(sentence) if name}


def write_fake_week(folder, risk_levels):
    folder.mkdir()
    summary = {"latest_data_year": 2026, "latest_data_week": 47, "latest_data_week_start": "2026-11-22"}
    (folder / "summary.json").write_text(json.dumps(summary))
    pd.DataFrame({
        "district": ["Gombak", "Sepang", "Gombak", "Sepang"],
        "weeks_ahead": [2, 2, 4, 4],
        "target_year": 2026,
        "target_week": [49, 49, 51, 51],
        "forecast_cases": [146.0, 40.0, 143.0, 41.0],
        "high_from": [123.0, 44.0, 123.0, 44.0],
        "risk_level": risk_levels,
    }).to_csv(folder / "forecasts.csv", index=False)
    pd.DataFrame({
        "district": ["Gombak", "Gombak"],
        "feature": ["rainfall_last_4_weeks_mm", "target_week_of_year"],
        "weeks_ahead": [2, 2],
        "effect_pct": [4.7, -1.2],
    }).to_csv(folder / "reasons.csv", index=False)
    gpd.GeoDataFrame({
        "rank": [1],
        "site_id": ["S0001"],
        "district": ["Gombak"],
        "area_ha": [10.7],
        "population_within_1km": [9801.0],
        "bare_share_pct": [72.1],
        "latitude": [3.31808],
        "longitude": [101.54858],
    }, geometry=[Point(101.54858, 3.31808).buffer(0.001)], crs=4326).to_file(folder / "sites.geojson", driver="GeoJSON")


def test_every_sentence_has_both_languages_with_the_same_placeholders():
    texts = pd.read_csv(TEXT_FILE)
    assert texts["key"].is_unique
    assert texts[["english", "malay"]].notna().all().all()
    for sentence in texts.itertuples():
        assert placeholders(sentence.english) == placeholders(sentence.malay), sentence.key


def test_english_report(tmp_path):
    folder = tmp_path / "2026_W47"
    write_fake_week(folder, ["high", "normal", "normal", "normal"])
    report = weekly_report(folder, "en")
    assert "Case data up to week 47 of 2026" in report
    assert "- **Gombak**: high risk in 2 weeks, about 146 cases (high from 123)." in report
    assert "rainfall in the last 4 weeks (up 4.7%); time of year (down 1.2%)" in report
    assert "| Sepang | 40 (normal) | 41 (normal) |" in report
    assert "about 9,801 people within 1 km, 72% still bare earth" in report
    assert "https://www.google.com/maps?q=3.31808,101.54858" in report


def test_malay_report_and_quiet_week(tmp_path):
    folder = tmp_path / "2026_W47"
    write_fake_week(folder, ["normal", "normal", "normal", "normal"])
    write_reports(folder)
    malay_report = (folder / "report_ms.md").read_text()
    assert "Tiada daerah yang diramal melebihi julat biasanya." in malay_report
    assert "| Gombak | 146 (biasa) | 143 (biasa) |" in malay_report
    assert (folder / "report_en.md").exists()
