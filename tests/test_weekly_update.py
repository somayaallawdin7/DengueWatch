import numpy as np
import pandas as pd

from denguewatch.features.forecast_features import FEATURE_COLUMNS, forecast_table
from denguewatch.ingest.build_weekly_cases import epi_weeks_between
from denguewatch.models.lightgbm_forecast import feature_contributions, forecast_latest_week
from denguewatch.weekly_report import report_texts
from denguewatch.weekly_update import district_forecasts, risk_thresholds


def weekly_tables(weeks=120):
    random_numbers = np.random.default_rng(0)
    rows = []
    for district, usual_cases in [("Petaling", 200), ("Sepang", 40)]:
        for year, week in epi_weeks_between((2024, 1), (2030, 1))[:weeks]:
            rows.append({"district": district, "epi_year": year, "epi_week": week,
                         "cases": random_numbers.poisson(usual_cases)})
    weekly_cases = pd.DataFrame(rows)
    weekly_cases["cases"] = weekly_cases["cases"].astype("Int64")
    weekly_weather = weekly_cases[["district", "epi_year", "epi_week"]].assign(
        rainfall_mm=50.0, humidity_mean_pct=80.0, temperature_mean_c=27.0)
    return weekly_cases, weekly_weather


def test_every_feature_has_a_plain_name():
    assert set(FEATURE_COLUMNS) <= set(report_texts("en"))
    assert set(FEATURE_COLUMNS) <= set(report_texts("ms"))


def test_risk_thresholds_are_per_district():
    weekly_cases, weekly_weather = weekly_tables()
    thresholds = risk_thresholds(weekly_cases)
    assert thresholds.loc["Petaling", "high_from"] > thresholds.loc["Sepang", "very_high_from"]
    assert (thresholds["very_high_from"] >= thresholds["high_from"]).all()


def test_contributions_add_up_to_the_prediction():
    weekly_cases, weekly_weather = weekly_tables()
    table = forecast_table(weekly_cases, weekly_weather, 2)
    last_year, last_week = weekly_cases[["epi_year", "epi_week"]].iloc[-1]
    model, rows = forecast_latest_week(table, last_year, last_week)
    contributions = feature_contributions(model, rows)
    starting_point = model.predict(rows[FEATURE_COLUMNS], pred_contrib=True)[:, -1]
    assert np.allclose(contributions.sum(axis=1) + starting_point, model.predict(rows[FEATURE_COLUMNS]))


def test_forecasts_cover_every_district_at_2_and_4_weeks():
    weekly_cases, weekly_weather = weekly_tables()
    last_year, last_week = weekly_cases[["epi_year", "epi_week"]].iloc[-1]
    forecasts, reasons = district_forecasts(weekly_cases, weekly_weather, None, last_year, last_week)
    assert sorted(zip(forecasts["district"], forecasts["weeks_ahead"])) == [
        ("Petaling", 2), ("Petaling", 4), ("Sepang", 2), ("Sepang", 4)]
    assert set(forecasts["risk_level"]) <= {"normal", "high", "very high"}
    assert len(reasons) == 4 * len(FEATURE_COLUMNS)
