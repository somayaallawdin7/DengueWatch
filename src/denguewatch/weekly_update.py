import json
from datetime import datetime, timedelta

import geopandas as gpd
import numpy as np
import pandas as pd

from denguewatch.config import DATA_DIR, PROCESSED_DIR
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.features.forecast_features import forecast_table
from denguewatch.ingest.build_cleared_land import CLEARED_LAND_PARQUET
from denguewatch.models.lightgbm_forecast import feature_contributions, forecast_cases, forecast_latest_week
from denguewatch.sites.find_sites import SITES_DIR
from denguewatch.sites.rank_sites import district_outlook, score_sites

OUTPUTS_DIR = DATA_DIR / "outputs"
RISK_HISTORY_WEEKS = 156

FEATURE_NAMES = {
    "district": "usual pattern in this district",
    "log_average_last_4_weeks": "cases in the last 4 weeks",
    "latest_week_vs_average": "latest week compared with the 4-week average",
    "one_week_before_vs_average": "the week before compared with the 4-week average",
    "two_weeks_before_vs_average": "two weeks before compared with the 4-week average",
    "three_weeks_before_vs_average": "three weeks before compared with the 4-week average",
    "last_8_weeks_vs_last_4_weeks": "trend over the last 8 weeks",
    "last_52_weeks_vs_last_4_weeks": "recent cases compared with the past year",
    "target_week_of_year": "time of year",
    "rainfall_last_4_weeks_mm": "rainfall in the last 4 weeks",
    "rainfall_4_weeks_before_that_mm": "rainfall 5 to 8 weeks ago",
    "humidity_last_4_weeks_pct": "humidity in the last 4 weeks",
    "humidity_4_weeks_before_that_pct": "humidity 5 to 8 weeks ago",
    "temperature_last_4_weeks_c": "temperature in the last 4 weeks",
    "newly_cleared_share_pct": "newly cleared land",
}


def risk_thresholds(weekly_cases):
    recent = weekly_cases.sort_values(["epi_year", "epi_week"]).groupby("district").tail(RISK_HISTORY_WEEKS)
    thresholds = recent.groupby("district")["cases"].quantile([0.75, 0.9]).unstack()
    thresholds.columns = ["high_from", "very_high_from"]
    return thresholds.round(1)


def district_forecasts(weekly_cases, weekly_weather, cleared_land, year, week):
    thresholds = risk_thresholds(weekly_cases)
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
        reasons_table["reason"] = reasons_table["feature"].map(FEATURE_NAMES)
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
    sites_file = sorted(SITES_DIR.glob("*.geojson"))[-1]

    forecasts, reasons = district_forecasts(weekly_cases, weekly_weather, cleared_land, year, week)
    sites = ranked_sites(sites_file, weekly_cases, weekly_weather, cleared_land, year, week)

    folder = OUTPUTS_DIR / f"{year}_W{week:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(folder / "forecasts.csv", index=False)
    reasons.to_csv(folder / "reasons.csv", index=False)
    sites.to_file(folder / "sites.geojson", driver="GeoJSON")
    summary = {
        "latest_data_year": year,
        "latest_data_week": week,
        "latest_data_week_start": str(epi_week_start(year, week)),
        "sites_period": sites_file.stem,
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=2))

    print("data up to", year, "week", week)
    print(forecasts[["district", "weeks_ahead", "target_week", "forecast_cases", "high_from",
                     "very_high_from", "risk_level"]].to_string(index=False))
    print("saved to", folder)
