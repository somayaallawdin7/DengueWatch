import sys

import geopandas as gpd
import pandas as pd

from denguewatch.config import MALAYSIA_METRIC_CRS
from denguewatch.ingest.collect_idengue_outbreaks import OUTBREAKS_DIR
from denguewatch.sites.rank_sites import RESULTS_DIR


def to_points(table):
    table = table.dropna(subset=["latitude", "longitude"])
    points = gpd.points_from_xy(table["longitude"], table["latitude"])
    return gpd.GeoDataFrame(table, geometry=points, crs=4326).to_crs(MALAYSIA_METRIC_CRS)


def km_to_nearest_outbreak(sites, outbreaks):
    nearest = gpd.sjoin_nearest(to_points(sites), to_points(outbreaks)[["geometry"]], distance_col="metres")
    return (nearest.groupby(level=0)["metres"].min() / 1000).round(2)


def compare_rankings(sites, top_count=50):
    rankings = {
        "risk_score": sites["risk_score"],
        "population_only": sites["population_within_1km"],
        "area_only": sites["area_ha"],
    }
    rows = []
    for name, values in rankings.items():
        in_top = values.rank(ascending=False, method="first") <= top_count
        row = {"ranking": name,
               "correlation_with_closeness": round(values.corr(-sites["outbreak_km"], method="spearman"), 3)}
        for distance_km in [1, 2]:
            near_outbreak = sites["outbreak_km"] <= distance_km
            row[f"top_{top_count}_within_{distance_km}km_pct"] = round(near_outbreak[in_top].mean() * 100, 1)
            row[f"others_within_{distance_km}km_pct"] = round(near_outbreak[~in_top].mean() * 100, 1)
        rows.append(row)
    return pd.DataFrame(rows)


if __name__ == "__main__":
    year, week, snapshot = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]

    sites = pd.read_csv(RESULTS_DIR / f"site_priority_{year}_W{week:02d}.csv")
    outbreaks = pd.read_parquet(OUTBREAKS_DIR / f"{snapshot}.parquet")
    sites["outbreak_km"] = km_to_nearest_outbreak(sites, outbreaks)
    print("located outbreak places:", outbreaks["latitude"].notna().sum(), "of", len(outbreaks))

    comparison = compare_rankings(sites)
    comparison.to_csv(RESULTS_DIR / f"site_check_{year}_W{week:02d}_{snapshot}.csv", index=False)
    print(comparison.to_string(index=False))
