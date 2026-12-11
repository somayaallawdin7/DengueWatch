import pandas as pd

from denguewatch.monitoring import checked_forecasts, recent_errors


def write_forecasts(folder, target_week, forecast_cases):
    folder.mkdir()
    pd.DataFrame({
        "district": ["Gombak", "Sepang"],
        "weeks_ahead": [2, 2],
        "target_year": 2026,
        "target_week": target_week,
        "forecast_cases": forecast_cases,
        "latest_week_cases": [100.0, 40.0],
    }).to_csv(folder / "forecasts.csv", index=False)


def test_only_forecasts_with_known_cases_are_checked(tmp_path):
    write_forecasts(tmp_path / "2026_W46", 48, [110.0, 40.0])
    write_forecasts(tmp_path / "2026_W47", 49, [120.0, 45.0])
    weekly_cases = pd.DataFrame({
        "district": ["Gombak", "Sepang", "Gombak", "Sepang"],
        "epi_year": 2026,
        "epi_week": [48, 48, 49, 49],
        "cases": pd.array([100, 40, None, None], dtype="Int64"),
    })
    checked = checked_forecasts([tmp_path / "2026_W46", tmp_path / "2026_W47"], weekly_cases)
    assert list(checked["made_with_data_up_to"]) == ["2026_W46", "2026_W46"]
    assert list(checked["actual_cases"]) == [100.0, 40.0]


def test_recent_error_uses_only_the_last_weeks():
    checked = pd.DataFrame({
        "weeks_ahead": 2,
        "target_year": 2026,
        "target_week": range(1, 11),
        "forecast_cases": [1000.0, 1000.0] + [100.0] * 8,
        "latest_week_cases": [100.0] * 10,
        "actual_cases": [100.0] * 10,
    })
    errors = recent_errors(checked, {2: 26.7})
    assert errors.loc[0, "weeks_checked"] == 8
    assert errors.loc[0, "model_error_pct"] == 0.0
    assert errors.loc[0, "validation_error_pct"] == 26.7
