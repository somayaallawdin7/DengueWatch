import argparse

import pandas as pd

from denguewatch.config import PROJECT_ROOT
from denguewatch.ingest.build_weekly_cases import WEEKLY_CASES_PARQUET
from denguewatch.models.baselines import BASELINE_MODELS, baseline_forecasts
from denguewatch.models.evaluation import add_period, rows_with_known_cases, score_models

RESULTS_DIR = PROJECT_ROOT / "reports" / "results"
WEEKS_AHEAD_OPTIONS = [2, 4]


def evaluate(weekly_cases, period):
    overall, per_district = [], []
    for weeks_ahead in WEEKS_AHEAD_OPTIONS:
        forecasts = rows_with_known_cases(add_period(baseline_forecasts(weekly_cases, weeks_ahead)))
        forecasts = forecasts[forecasts["period"] == period]
        overall.append(score_models(forecasts, BASELINE_MODELS).assign(weeks_ahead=weeks_ahead))
        for district, district_forecasts in forecasts.groupby("district"):
            per_district.append(score_models(district_forecasts, BASELINE_MODELS)
                                .assign(weeks_ahead=weeks_ahead, district=district))
    return pd.concat(overall, ignore_index=True), pd.concat(per_district, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description="Score baseline forecasts.")
    parser.add_argument("--period", choices=["validation", "test"], default="validation")
    args = parser.parse_args()

    overall, per_district = evaluate(pd.read_parquet(WEEKLY_CASES_PARQUET), args.period)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    overall.to_csv(RESULTS_DIR / f"baselines_{args.period}.csv", index=False)
    per_district.to_csv(RESULTS_DIR / f"baselines_{args.period}_by_district.csv", index=False)

    print(f"Baselines, {args.period} period\n")
    print(overall.set_index(["weeks_ahead", "model"]).to_string())
    print("\nTypical percent error per district:")
    for weeks_ahead in WEEKS_AHEAD_OPTIONS:
        table = (per_district[per_district["weeks_ahead"] == weeks_ahead]
                 .pivot(index="district", columns="model", values="typical_percent_error")[BASELINE_MODELS])
        print(f"\n{weeks_ahead} weeks ahead\n{table.to_string()}")


if __name__ == "__main__":
    main()
