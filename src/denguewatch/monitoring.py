import sys

import pandas as pd

from denguewatch.config import OUTPUTS_DIR, PROCESSED_DIR, PROJECT_ROOT
from denguewatch.models.evaluation import typical_percent_error

FORECAST_ERRORS_CSV = OUTPUTS_DIR / "forecast_errors.csv"
VALIDATION_RESULTS_CSV = PROJECT_ROOT / "reports" / "results" / "lightgbm_validation.csv"
RECENT_WEEKS = 8
WARNING_RATIO = 1.5


def checked_forecasts(output_folders, weekly_cases):
    tables = []
    for folder in output_folders:
        forecasts = pd.read_csv(folder / "forecasts.csv")
        forecasts["made_with_data_up_to"] = folder.name
        tables.append(forecasts)
    forecasts = pd.concat(tables, ignore_index=True)

    actual = weekly_cases.rename(columns={"epi_year": "target_year", "epi_week": "target_week",
                                          "cases": "actual_cases"})
    actual = actual[["district", "target_year", "target_week", "actual_cases"]].dropna()
    checked = forecasts.merge(actual, on=["district", "target_year", "target_week"])
    checked["actual_cases"] = checked["actual_cases"].astype(float)
    columns = ["made_with_data_up_to", "district", "weeks_ahead", "target_year", "target_week",
               "forecast_cases", "latest_week_cases", "actual_cases"]
    return checked[columns]


def recent_errors(checked, validation_errors):
    rows = []
    for weeks_ahead, forecasts in checked.groupby("weeks_ahead"):
        target_weeks = list(zip(forecasts["target_year"], forecasts["target_week"]))
        recent_weeks = sorted(set(target_weeks))[-RECENT_WEEKS:]
        is_recent = [target_week in recent_weeks for target_week in target_weeks]
        recent = forecasts[is_recent]
        model_error = typical_percent_error(recent["actual_cases"], recent["forecast_cases"])
        simple_rule_error = typical_percent_error(recent["actual_cases"], recent["latest_week_cases"])
        rows.append({
            "weeks_ahead": weeks_ahead,
            "weeks_checked": len(recent_weeks),
            "model_error_pct": round(model_error, 1),
            "same_as_latest_week_error_pct": round(simple_rule_error, 1),
            "validation_error_pct": validation_errors[weeks_ahead],
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    weekly_cases = pd.read_parquet(PROCESSED_DIR / "weekly_cases.parquet")
    output_folders = sorted(folder for folder in OUTPUTS_DIR.glob("*_W*") if (folder / "forecasts.csv").exists())
    checked = checked_forecasts(output_folders, weekly_cases)
    checked.to_csv(FORECAST_ERRORS_CSV, index=False)
    if checked.empty:
        print("no forecast has reached its target week yet")
        sys.exit()

    validation = pd.read_csv(VALIDATION_RESULTS_CSV)
    lightgbm_validation = validation[validation["model"] == "lightgbm"]
    validation_errors = lightgbm_validation.set_index("weeks_ahead")["typical_percent_error"]
    errors = recent_errors(checked, validation_errors)
    print(errors.to_string(index=False))

    full_check = errors["weeks_checked"] == RECENT_WEEKS
    too_high = errors["model_error_pct"] > WARNING_RATIO * errors["validation_error_pct"]
    if (full_check & too_high).any():
        print(f"warning: over the last {RECENT_WEEKS} weeks the error is more than "
              f"{WARNING_RATIO} times the validation error, the model needs a look")
        sys.exit(1)
