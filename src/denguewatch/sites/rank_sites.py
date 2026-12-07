import sys
from datetime import timedelta

import geopandas as gpd
import pandas as pd

from denguewatch.config import PROCESSED_DIR, PROJECT_ROOT
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.features.forecast_features import forecast_table
from denguewatch.ingest.build_cleared_land import CLEARED_LAND_PARQUET
from denguewatch.models.lightgbm_forecast import forecast_cases, train_model, training_rows
from denguewatch.sites.find_sites import site_path

RESULTS_DIR = PROJECT_ROOT / "reports" / "results"

WEIGHTS = {
    "population_within_1km": 0.35,
    "bare_share_pct": 0.20,
    "district_outlook_ratio": 0.20,
    "peak_water_probability_pct": 0.15,
    "area_ha": 0.10,
}
REASONS = {
    "population_within_1km": "about {population_within_1km:,.0f} people live within 1 km",
    "bare_share_pct": "{bare_share_pct:.0f}% of the site is still bare earth",
    "district_outlook_ratio": "{district} is forecast at {district_outlook_ratio:.1f}x its usual cases",
    "peak_water_probability_pct": "signs of standing water ({peak_water_probability_pct:.0f}% water at most)",
    "area_ha": "large site ({area_ha:.0f} ha)",
}


def district_outlook(weekly_cases, weekly_weather, cleared_land, year, week):
    table = forecast_table(weekly_cases, weekly_weather, 2, cleared_land)
    rows = table[(table["forecast_year"] == year) & (table["forecast_week"] == week)].copy()
    rows["target_week_of_year"] = epi_week_of(epi_week_start(year, week) + timedelta(weeks=2))[1]
    model = train_model(training_rows(table, rows["week_index"].max()))

    last_year = weekly_cases.sort_values(["epi_year", "epi_week"]).groupby("district").tail(52)
    usual = last_year.groupby("district")["cases"].mean()

    outlook = pd.DataFrame({"district": rows["district"].astype(str).values})
    outlook["forecast_cases"] = forecast_cases(model, rows).round()
    outlook["typical_weekly_cases"] = outlook["district"].map(usual).round(1)
    outlook["district_outlook_ratio"] = (outlook["forecast_cases"] / outlook["typical_weekly_cases"]).round(2)
    return outlook


def score_sites(sites):
    points = pd.DataFrame(index=sites.index)
    for column, weight in WEIGHTS.items():
        points[column] = sites[column].rank(pct=True).fillna(0.5) * weight

    sites = sites.copy()
    sites["risk_score"] = (points.sum(axis=1) / sum(WEIGHTS.values()) * 100).round(1)

    reasons = []
    for i, site in sites.iterrows():
        top_two = [column for column in points.loc[i].sort_values(ascending=False).index
                   if pd.notna(site[column])][:2]
        reasons.append("; ".join(REASONS[column].format(**site) for column in top_two))
    sites["reasons"] = reasons

    sites = sites.sort_values("risk_score", ascending=False).reset_index(drop=True)
    sites.insert(0, "rank", range(1, len(sites) + 1))
    return sites


if __name__ == "__main__":
    year, week = int(sys.argv[1]), int(sys.argv[2])

    weekly_cases = pd.read_parquet(PROCESSED_DIR / "weekly_cases.parquet")
    weekly_weather = pd.read_parquet(PROCESSED_DIR / "weekly_weather.parquet")
    cleared_land = pd.read_parquet(CLEARED_LAND_PARQUET)
    outlook = district_outlook(weekly_cases, weekly_weather, cleared_land, year, week)
    print(outlook)

    sites = gpd.read_file(site_path(year, week)).merge(outlook, on="district", how="left")
    ranked = score_sites(sites)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ranked.drop(columns="geometry").to_csv(RESULTS_DIR / f"site_priority_{year}_W{week:02d}.csv", index=False)
    print(ranked[["rank", "site_id", "district", "area_ha", "risk_score", "reasons"]].head(15).to_string())
