import sys
from datetime import date, timedelta

import ee
import geopandas as gpd

from denguewatch.config import MALAYSIA_METRIC_CRS, SITES_DIR
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.geo.boundaries import DISTRICTS_GEOJSON
from denguewatch.ingest.build_cleared_land import (
    DYNAMIC_WORLD,
    FIRST_PERIOD_END,
    connect_to_earth_engine,
    districts_for_earth_engine,
    land_change,
    period_end_weeks,
    window_end_date,
)

WORLDPOP = "WorldPop/GP/100m/R2025A/v1/pop"
MIN_SITE_HECTARES = 1


def site_path(year, week):
    return SITES_DIR / f"{year}_W{week:02d}.geojson"


def population_within_1km():
    population = (ee.ImageCollection(WORLDPOP)
                  .filter(ee.Filter.eq("country", "MYS"))
                  .filter(ee.Filter.eq("year", 2025))
                  .first()
                  .unmask(0))
    circle = ee.Kernel.circle(1000, "meters", normalize=False)
    total = population.reduceNeighborhood(ee.Reducer.sum(), circle).reproject(population.projection())
    return total.rename("population_within_1km")


def recent_water(region, end):
    start = end - timedelta(weeks=13)
    images = ee.ImageCollection(DYNAMIC_WORLD).filterBounds(region).filterDate(str(start), str(end))
    return images.select("water").mean().multiply(100).rename("water_probability_pct")


def measure_sites(region, year, week):
    change = land_change(region, year, week)
    half_year_ago = epi_week_of(epi_week_start(year, week) - timedelta(weeks=26))
    earlier_change = land_change(region, *half_year_ago)

    cleared = change.select("newly_cleared").selfMask()
    sites = cleared.reduceToVectors(geometry=region, scale=20, geometryType="polygon",
                                    eightConnected=True, maxPixels=1e10, tileScale=4)
    sites = sites.map(lambda site: site.set("area_ha", site.geometry().area(1).divide(10_000)))
    sites = sites.filter(ee.Filter.gte("area_ha", MIN_SITE_HECTARES))

    layers = ee.Image.cat([
        change.select("newly_bare").multiply(100).rename("bare_share_pct"),
        earlier_change.select("newly_cleared").multiply(100).rename("cleared_half_year_ago_pct"),
        recent_water(region, window_end_date(year, week)),
        population_within_1km(),
    ])
    reducer = ee.Reducer.mean().combine(ee.Reducer.max().setOutputs(["peak"]), sharedInputs=True)
    return layers.reduceRegions(collection=sites, reducer=reducer, scale=20, tileScale=4)


def find_sites(year, week):
    region = districts_for_earth_engine().geometry()
    features = measure_sites(region, year, week).getInfo()["features"]
    sites = gpd.GeoDataFrame.from_features(features, crs="EPSG:4326")

    sites = sites.rename(columns={
        "bare_share_pct_mean": "bare_share_pct",
        "cleared_half_year_ago_pct_mean": "cleared_half_year_ago_pct",
        "water_probability_pct_mean": "water_probability_pct",
        "water_probability_pct_peak": "peak_water_probability_pct",
        "population_within_1km_peak": "population_within_1km",
    })
    columns = ["area_ha", "bare_share_pct", "cleared_half_year_ago_pct", "water_probability_pct",
               "peak_water_probability_pct", "population_within_1km"]
    sites = sites[columns + ["geometry"]]
    sites[columns] = sites[columns].astype(float).round(1)

    centres = sites.to_crs(MALAYSIA_METRIC_CRS).centroid.to_crs(4326)
    districts = gpd.read_file(DISTRICTS_GEOJSON)[["district", "geometry"]]
    sites["district"] = gpd.sjoin(gpd.GeoDataFrame(geometry=centres), districts, how="left")["district"]
    sites["latitude"] = centres.y.round(5)
    sites["longitude"] = centres.x.round(5)

    sites = sites.sort_values("area_ha", ascending=False).reset_index(drop=True)
    sites.insert(0, "site_id", [f"S{number:04d}" for number in range(1, len(sites) + 1)])
    sites["epi_year"] = year
    sites["epi_week"] = week
    return sites


if __name__ == "__main__":
    if len(sys.argv) == 3:
        year, week = int(sys.argv[1]), int(sys.argv[2])
    else:
        year, week = period_end_weeks(FIRST_PERIOD_END, date.today())[-1]
    if site_path(year, week).exists():
        print("sites for", year, week, "already found")
        sys.exit()

    connect_to_earth_engine()
    sites = find_sites(year, week)
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    sites.to_file(site_path(year, week), driver="GeoJSON")
    print(len(sites), "sites for", year, week)
    print(sites["district"].value_counts())
