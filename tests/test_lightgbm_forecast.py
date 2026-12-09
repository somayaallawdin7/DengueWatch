import numpy as np
import pandas as pd

from denguewatch.features.forecast_features import forecast_table
from denguewatch.ingest.build_weekly_cases import epi_weeks_between
from denguewatch.models.lightgbm_forecast import training_rows


def weekly_tables(cases, first_week=(2025, 1)):
    weeks = epi_weeks_between(first_week, (2030, 1))[:len(cases)]
    week_rows = pd.DataFrame({"district": "Petaling",
                              "epi_year": [year for year, week in weeks],
                              "epi_week": [week for year, week in weeks]})
    weekly_cases = week_rows.assign(cases=pd.array(cases, dtype="Int64"))
    weekly_weather = week_rows.assign(rainfall_mm=10.0, humidity_mean_pct=80.0, temperature_mean_c=27.0)
    return weekly_cases, weekly_weather


def test_target_is_the_count_weeks_ahead():
    weekly_cases, weekly_weather = weekly_tables([10, 20, 30, 40, 50, 60])
    table = forecast_table(weekly_cases, weekly_weather, weeks_ahead=2)
    first_row = table.iloc[0]
    assert (first_row.epi_year, first_row.epi_week, first_row.actual_cases) == (2025, 3, 30)


def test_features_do_not_change_when_later_weeks_change():
    original = list(range(10, 70))
    changed = original[:30] + [999] * 30
    features = [forecast_table(*weekly_tables(cases), weeks_ahead=2) for cases in (original, changed)]
    feature_columns = [column for column in features[0].columns if column not in ("actual_cases", "target_change")]
    pd.testing.assert_frame_equal(features[0].loc[:29, feature_columns], features[1].loc[:29, feature_columns])


def test_training_rows_only_have_targets_known_by_the_forecast_week():
    table = forecast_table(*weekly_tables(list(range(10, 40))), weeks_ahead=4)
    rows = training_rows(table, forecast_week_index=20)
    assert (rows["week_index"] + 4).max() == 20
    assert len(rows) == 17


def test_forecast_features_are_relative_to_the_recent_average():
    table = forecast_table(*weekly_tables([10, 10, 10, 10, 10, 10]), weeks_ahead=2)
    assert np.isclose(table.loc[3, "latest_week_vs_average"], 0.0)
    assert np.isclose(table.loc[3, "target_change"], 0.0)


def test_cleared_land_is_carried_forward_only_until_the_next_measurement():
    weekly_cases, weekly_weather = weekly_tables(list(range(10, 20)))
    cleared_land = pd.DataFrame({"district": "Petaling", "epi_year": 2025, "epi_week": [2],
                                 "newly_cleared_share_pct": [1.5]})
    table = forecast_table(weekly_cases, weekly_weather, weeks_ahead=2, cleared_land=cleared_land)
    values = table.set_index("forecast_week")["newly_cleared_share_pct"]
    assert np.isnan(values[1])
    assert (values[2:5] == 1.5).all()
    assert np.isnan(values[6])
