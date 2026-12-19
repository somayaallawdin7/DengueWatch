import argparse
import json
import os
import time
from datetime import date, timedelta

import ee
import geopandas as gpd
import pandas as pd

from denguewatch.config import PROCESSED_DIR, RAW_DIR
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.geo.boundaries import DISTRICTS_GEOJSON

CLEARED_LAND_RAW_DIR = RAW_DIR / "cleared_land"
CLEARED_LAND_PARQUET = PROCESSED_DIR / "cleared_land_by_district.parquet"

DYNAMIC_WORLD = "GOOGLE/DYNAMICWORLD/V1"
VEGETATION_BANDS = ["trees", "grass", "crops", "shrub_and_scrub", "flooded_vegetation"]
WINDOW_WEEKS = 26
MIN_CLEAR_OBSERVATIONS = 1
COMPARE_WITH_WEEKS_BEFORE = 52
WEEKS_BETWEEN_MEASUREMENTS = 4
PROBABILITY_THRESHOLD = 0.5
MIN_OBSERVED_SHARE_PCT = 30
SCALE_METRES = 20
FIRST_PERIOD_END = (2021, 4)
MAX_ATTEMPTS = 3


def connect_to_earth_engine():
    key_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if key_file:
        credentials = ee.ServiceAccountCredentials(key_file=key_file)
        ee.Initialize(credentials, project=credentials.project_id)
    else:
        ee.Initialize()


def districts_for_earth_engine():
    districts = gpd.read_file(DISTRICTS_GEOJSON)[["district", "geometry"]]
    return ee.FeatureCollection(json.loads(districts.to_json()))


def window_end_date(epi_year, epi_week):
    return epi_week_start(epi_year, epi_week) + timedelta(days=7)


def mean_probabilities(region, end):
    start = end - timedelta(weeks=WINDOW_WEEKS)
    images = ee.ImageCollection(DYNAMIC_WORLD).filterBounds(region).filterDate(start.isoformat(), end.isoformat())
    enough_views = images.select("bare").count().gte(MIN_CLEAR_OBSERVATIONS)
    mean = images.select(["bare", "built"] + VEGETATION_BANDS).mean().updateMask(enough_views)
    vegetation = mean.select(VEGETATION_BANDS).reduce(ee.Reducer.sum()).rename("vegetation")
    return mean.select(["bare", "built"]).addBands(vegetation)


def land_change(region, epi_year, epi_week):
    end = window_end_date(epi_year, epi_week)
    now = mean_probabilities(region, end)
    year_before = mean_probabilities(region, end - timedelta(weeks=COMPARE_WITH_WEEKS_BEFORE))

    observed = now.select("bare").mask().And(year_before.select("vegetation").mask())
    was_vegetation = observed.And(year_before.select("vegetation").gt(PROBABILITY_THRESHOLD))
    is_cleared = now.select("bare").add(now.select("built")).gt(PROBABILITY_THRESHOLD)
    is_bare = now.select("bare").gt(PROBABILITY_THRESHOLD)
    return ee.Image.cat([
        observed.rename("observed"),
        was_vegetation.rename("was_vegetation"),
        was_vegetation.And(is_cleared).rename("newly_cleared"),
        was_vegetation.And(is_bare).rename("newly_bare"),
    ]).unmask(0)


def cleared_land_areas(region, epi_year, epi_week):
    change = land_change(region, epi_year, epi_week)
    pixel_hectares = ee.Image.pixelArea().divide(10_000)
    return ee.Image.cat([
        pixel_hectares.updateMask(change.select("observed")).rename("observed_ha"),
        pixel_hectares.updateMask(change.select("was_vegetation")).rename("vegetation_year_before_ha"),
        pixel_hectares.updateMask(change.select("newly_cleared")).rename("newly_cleared_ha"),
        pixel_hectares.updateMask(change.select("newly_bare")).rename("newly_bare_ha"),
    ])


def measure_period(districts, epi_year, epi_week):
    areas = cleared_land_areas(districts.geometry(), epi_year, epi_week)
    totals = areas.reduceRegions(collection=districts, reducer=ee.Reducer.sum(), scale=SCALE_METRES, tileScale=4)
    rows = [feature["properties"] for feature in totals.getInfo()["features"]]
    table = pd.DataFrame(rows)[["district", "observed_ha", "vegetation_year_before_ha",
                                "newly_cleared_ha", "newly_bare_ha"]]
    return table.assign(epi_year=epi_year, epi_week=epi_week).round(1)


def period_end_weeks(first_period_end, last_day):
    periods = []
    week_start = epi_week_start(*first_period_end)
    while week_start + timedelta(days=7) <= last_day:
        periods.append(epi_week_of(week_start))
        week_start += timedelta(weeks=WEEKS_BETWEEN_MEASUREMENTS)
    return periods


def period_csv_path(epi_year, epi_week):
    return CLEARED_LAND_RAW_DIR / f"{epi_year}_W{epi_week:02d}.csv"


def download_periods(periods):
    CLEARED_LAND_RAW_DIR.mkdir(parents=True, exist_ok=True)
    districts = districts_for_earth_engine()
    for number, (epi_year, epi_week) in enumerate(periods, start=1):
        path = period_csv_path(epi_year, epi_week)
        if path.exists():
            continue
        started = time.monotonic()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                measure_period(districts, epi_year, epi_week).to_csv(path, index=False)
                break
            except ee.EEException as error:
                if attempt == MAX_ATTEMPTS:
                    raise
                print(f"  {epi_year}-W{epi_week:02d} failed ({error}); retrying")
                time.sleep(30 * attempt)
        print(f"[{number}/{len(periods)}] {epi_year}-W{epi_week:02d} done in {time.monotonic() - started:.0f}s")
        time.sleep(2)


def combine_periods(periods):
    tables = [pd.read_csv(period_csv_path(*period)) for period in periods]
    combined = pd.concat(tables, ignore_index=True)
    district_ha = gpd.read_file(DISTRICTS_GEOJSON).set_index("district")["area_km2"] * 100
    combined["observed_share_pct"] = (combined["observed_ha"] / combined["district"].map(district_ha) * 100).round(1)
    share = combined["newly_cleared_ha"] / combined["vegetation_year_before_ha"] * 100
    enough_seen = combined["observed_share_pct"] >= MIN_OBSERVED_SHARE_PCT
    combined["newly_cleared_share_pct"] = share.where(enough_seen).round(3)
    return combined.sort_values(["epi_year", "epi_week", "district"]).reset_index(drop=True)


def main():
    parser = argparse.ArgumentParser(description="Measure newly cleared land per district from Dynamic World.")
    parser.add_argument("--only-first", action="store_true")
    args = parser.parse_args()

    connect_to_earth_engine()
    periods = period_end_weeks(FIRST_PERIOD_END, date.today())
    if args.only_first:
        periods = periods[:1]
    download_periods(periods)
    table = combine_periods(periods)
    if not args.only_first:
        table.to_parquet(CLEARED_LAND_PARQUET, index=False)
    latest = table[(table["epi_year"] == periods[-1][0]) & (table["epi_week"] == periods[-1][1])]
    print(latest.to_string(index=False))
    print(f"\nPeriods hidden by clouds (less than {MIN_OBSERVED_SHARE_PCT}% seen): "
          f"{table['newly_cleared_share_pct'].isna().sum()} of {len(table)}")


if __name__ == "__main__":
    main()
