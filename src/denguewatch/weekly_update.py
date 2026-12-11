import json
import sys
from datetime import datetime, timedelta

import geopandas as gpd
import numpy as np
import pandas as pd

from denguewatch.config import OUTPUTS_DIR, PROCESSED_DIR, SITES_DIR
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.features.forecast_features import forecast_table
from denguewatch.ingest.build_cleared_land import CLEARED_LAND_PARQUET
from denguewatch.models.lightgbm_forecast import feature_contributions, forecast_cases, forecast_latest_week
from denguewatch.sites.rank_sites import district_outlook, score_sites
from denguewatch.weekly_report import report_texts, write_reports

RISK_HISTORY_WEEKS = 156


def risk_thresholds(weekly_cases):
    recent = weekly_cases.sort_values(["epi_year", "epi_week"]).groupby("district").tail(RISK_HISTORY_WEEKS)
    thresholds = recent.groupby("district")["cases"].quantile([0.75, 0.9]).unstack()
    thresholds.columns = ["high_from", "very_high_from"]
    return thresholds.round(1)


def district_forecasts(weekly_cases, weekly_weather, cleared_land, year, week):
    thresholds = risk_thresholds(weekly_cases)
    plain_names = report_texts("en")
    forecasts, reasons = [], []
    for weeks_ahead in [2, 4]:
        table = forecast_table(weekly_cases, weekly_weather, weeks_ahead, cleared_land)
        model, rows = forecast_latest_week(table, year, week)
        districts = rows["district"].astype(str).values
        target_year, target_week = epi_week_of(epi_week_start(year, week) + timedelta(weeks=weeks_ahead))

        forecast = pd.DataFrame({"district": districts})
        forecast["weeks_ahead"] = weeks_ahead
        forecast["target_year"] = target_year
        forecast["target_week"] = target_week
        forecast["target_week_start"] = str(epi_week_start(target_year, target_week))
        forecast["forecast_cases"] = forecast_cases(model, rows).round()
        forecast["latest_week_cases"] = rows["latest_week_cases"].values
        forecast["average_last_4_weeks"] = np.expm1(rows["log_average_last_4_weeks"].values).round(1)
        forecast = forecast.merge(thresholds, left_on="district", right_index=True)
        very_high = forecast["forecast_cases"] >= forecast["very_high_from"]
        high = forecast["forecast_cases"] >= forecast["high_from"]
        forecast["risk_level"] = np.select([very_high, high], ["very high", "high"], "normal")
        forecasts.append(forecast)

        contributions = feature_contributions(model, rows)
        contributions.index = districts
        reasons_table = contributions.stack().reset_index()
        reasons_table.columns = ["district", "feature", "log_effect"]
        reasons_table["weeks_ahead"] = weeks_ahead
        reasons_table["effect_pct"] = ((np.exp(reasons_table["log_effect"]) - 1) * 100).round(1)
        reasons_table["reason"] = reasons_table["feature"].map(plain_names)
        reasons.append(reasons_table)

    reasons = pd.concat(reasons, ignore_index=True)
    reasons["size"] = reasons["log_effect"].abs()
    reasons = reasons.sort_values(["weeks_ahead", "district", "size"], ascending=[True, True, False])
    return pd.concat(forecasts, ignore_index=True), reasons.drop(columns="size").reset_index(drop=True)


def ranked_sites(sites_file, weekly_cases, weekly_weather, cleared_land, year, week):
    sites = gpd.read_file(sites_file)
    outlook = district_outlook(weekly_cases, weekly_weather, cleared_land, year, week)
    return score_sites(sites.merge(outlook, on="district", how="left"))


if __name__ == "__main__":
    weekly_cases = pd.read_parquet(PROCESSED_DIR / "weekly_cases.parquet")
    weekly_weather = pd.read_parquet(PROCESSED_DIR / "weekly_weather.parquet")
    cleared_land = pd.read_parquet(CLEARED_LAND_PARQUET)

    known = weekly_cases.dropna(subset=["cases"])
    year, week = max(zip(known["epi_year"], known["epi_week"]))
    folder = OUTPUTS_DIR / f"{year}_W{week:02d}"
    if (folder / "summary.json").exists():
        print("results for", year, "week", week, "already made, waiting for the next report")
        sys.exit()
    sites_file = sorted(SITES_DIR.glob("*.geojson"))[-1]

    forecasts, reasons = district_forecasts(weekly_cases, weekly_weather, cleared_land, year, week)
    sites = ranked_sites(sites_file, weekly_cases, weekly_weather, cleared_land, year, week)

    folder.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(folder / "forecasts.csv", index=False)
    reasons.to_csv(folder / "reasons.csv", index=False)
    sites.drop(columns="geometry").to_csv(folder / "site_scores.csv", index=False)
    summary = {
        "latest_data_year": year,
        "latest_data_week": week,
        "latest_data_week_start": str(epi_week_start(year, week)),
        "sites_period": sites_file.stem,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))
    write_reports(folder)

    print("data up to", year, "week", week)
    print(forecasts[["district", "weeks_ahead", "target_week", "forecast_cases", "high_from",
                     "very_high_from", "risk_level"]].to_string(index=False))
    print("saved to", folder)
