import math

import numpy as np
import pandas as pd

from denguewatch.ingest.build_weekly_cases import epi_weeks_between
from denguewatch.models.baselines import baseline_forecasts
from denguewatch.models.evaluation import (
    period_of,
    rows_with_known_cases,
    score_models,
    typical_percent_error,
)


def weekly_series(cases, first_week=(2025, 1), district="Petaling"):
    weeks = epi_weeks_between(first_week, (2030, 1))[:len(cases)]
    return pd.DataFrame({
        "district": district,
        "epi_year": [year for year, week in weeks],
        "epi_week": [week for year, week in weeks],
        "cases": pd.array(cases, dtype="Int64"),
    })


def row_for(forecasts, year, week):
    return forecasts[(forecasts["epi_year"] == year) & (forecasts["epi_week"] == week)].iloc[0]


def test_same_as_latest_week_uses_the_count_two_weeks_earlier():
    forecasts = baseline_forecasts(weekly_series([10, 20, 30, 40, 50]), weeks_ahead=2)
    assert row_for(forecasts, 2025, 5).same_as_latest_week == 30


def test_average_of_last_4_weeks_ends_at_the_latest_known_week():
    forecasts = baseline_forecasts(weekly_series([10, 20, 30, 40, 50, 60]), weeks_ahead=2)
    assert row_for(forecasts, 2025, 6).average_of_last_4_weeks == (10 + 20 + 30 + 40) / 4


def test_no_forecast_when_latest_week_is_missing():
    forecasts = baseline_forecasts(weekly_series([10, 20, None, 40, 50]), weeks_ahead=2)
    row = row_for(forecasts, 2025, 5)
    assert math.isnan(row.same_as_latest_week) and math.isnan(row.average_of_last_4_weeks)


def test_same_week_last_year_maps_week_53_to_week_52():
    forecasts = baseline_forecasts(weekly_series(list(range(1, 200)), first_week=(2024, 1)), weeks_ahead=2)
    week_52_of_2024 = row_for(forecasts, 2024, 52).actual_cases
    assert row_for(forecasts, 2025, 53).same_week_last_year == week_52_of_2024


def test_periods_follow_the_target_week():
    assert period_of(2023, 26) == "training"
    assert period_of(2023, 27) == "validation"
    assert period_of(2024, 52) == "validation"
    assert period_of(2025, 1) == "test"


def test_typical_percent_error_treats_double_and_half_the_same():
    double = typical_percent_error(pd.Series([99.0]), pd.Series([199.0]))
    half = typical_percent_error(pd.Series([199.0]), pd.Series([99.0]))
    assert np.isclose(double, half)
    assert np.isclose(double, 100.0)


def test_reference_model_has_zero_improvement_on_the_same_rows():
    forecasts = rows_with_known_cases(baseline_forecasts(weekly_series([10, 20, 30, 40, 50, 60]), weeks_ahead=2))
    scores = score_models(forecasts, ["same_as_latest_week", "average_of_last_4_weeks"]).set_index("model")
    assert scores.loc["same_as_latest_week", "improvement_over_latest_week_pct"] == 0
    assert scores.loc["same_as_latest_week", "forecast_count"] == 4
