import argparse

import pandas as pd

from denguewatch.config import PROCESSED_DIR, PROJECT_ROOT
from denguewatch.ingest.build_cleared_land import CLEARED_LAND_PARQUET
from denguewatch.features.forecast_features import WEEK_KEY, forecast_table
from denguewatch.models.baselines import BASELINE_MODELS, baseline_forecasts
from denguewatch.models.evaluation import add_period, rows_with_known_cases, score_models
from denguewatch.models.lightgbm_forecast import week_by_week_forecasts

RESULTS_DIR = PROJECT_ROOT / "reports" / "results"
WEEKS_AHEAD_OPTIONS = [2, 4]
MODELS = [*BASELINE_MODELS, "lightgbm"]


def evaluate(weekly_cases, weekly_weather, cleared_land, period):
    overall, per_district, importances = [], [], []
    for weeks_ahead in WEEKS_AHEAD_OPTIONS:
        table = forecast_table(weekly_cases, weekly_weather, weeks_ahead, cleared_land).dropna(subset=["epi_year"])
        table = add_period(table.astype({"epi_year": int, "epi_week": int}))
        forecast_weeks = sorted(table.loc[table["period"] == period, "week_index"].unique())
        lightgbm_forecasts, importance = week_by_week_forecasts(table, forecast_weeks)

        forecasts = add_period(baseline_forecasts(weekly_cases, weeks_ahead))
        forecasts = forecasts.merge(lightgbm_forecasts.drop(columns="weeks_ahead"), on=WEEK_KEY, how="left")
        forecasts = rows_with_known_cases(forecasts[forecasts["period"] == period])

        overall.append(score_models(forecasts, MODELS).assign(weeks_ahead=weeks_ahead))
        for district, district_forecasts in forecasts.groupby("district"):
            per_district.append(score_models(district_forecasts, MODELS)
                                .assign(weeks_ahead=weeks_ahead, district=district))
        importances.append(importance.assign(weeks_ahead=weeks_ahead))
    return (pd.concat(overall, ignore_index=True), pd.concat(per_district, ignore_index=True),
            pd.concat(importances).rename_axis("feature").reset_index())


def main():
    parser = argparse.ArgumentParser(description="Score LightGBM against the baselines.")
    parser.add_argument("--period", choices=["validation", "test"], default="validation")
    args = parser.parse_args()

    weekly_cases = pd.read_parquet(PROCESSED_DIR / "weekly_cases.parquet")
    weekly_weather = pd.read_parquet(PROCESSED_DIR / "weekly_weather.parquet")
    cleared_land = pd.read_parquet(CLEARED_LAND_PARQUET)
    overall, per_district, importance = evaluate(weekly_cases, weekly_weather, cleared_land, args.period)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    overall.to_csv(RESULTS_DIR / f"lightgbm_{args.period}.csv", index=False)
    per_district.to_csv(RESULTS_DIR / f"lightgbm_{args.period}_by_district.csv", index=False)
    importance.to_csv(RESULTS_DIR / f"lightgbm_{args.period}_feature_importance.csv", index=False)

    print(f"LightGBM and baselines, {args.period} period\n")
    print(overall.set_index(["weeks_ahead", "model"]).to_string())
    for weeks_ahead in WEEKS_AHEAD_OPTIONS:
        table = (per_district[per_district["weeks_ahead"] == weeks_ahead]
                 .pivot(index="district", columns="model", values="typical_percent_error")[MODELS])
        print(f"\nTypical percent error per district, {weeks_ahead} weeks ahead\n{table.to_string()}")
        top_features = importance[importance["weeks_ahead"] == weeks_ahead].head(8)
        print(f"\nMost useful features, {weeks_ahead} weeks ahead")
        print(top_features[["feature", "share_of_gain_pct"]].to_string(index=False))


if __name__ == "__main__":
    main()
