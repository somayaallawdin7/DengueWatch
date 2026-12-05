import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from denguewatch.config import ADMIN2_GEOJSON, DISTRICT_BY_PCODE, PROCESSED_DIR, SELANGOR_STATE_PCODE

DISTRICTS_GEOJSON = PROCESSED_DIR / "selangor_districts.geojson"
WEATHER_POINTS_CSV = PROCESSED_DIR / "weather_points.csv"

ERA5_LAND_GRID_STEP_DEGREES = 0.1
POINTS_PER_DISTRICT = 3


def load_selangor_districts(geojson_path=ADMIN2_GEOJSON):
    admin_level_2 = gpd.read_file(geojson_path)
    selangor = admin_level_2[admin_level_2["adm1_pcode"] == SELANGOR_STATE_PCODE].copy()
    selangor["district"] = selangor["adm2_pcode"].map(DISTRICT_BY_PCODE)
    if selangor["district"].isna().any() or len(selangor) != len(DISTRICT_BY_PCODE):
        raise ValueError(f"unexpected Selangor districts in the map: {list(selangor['adm2_pcode'])}")
    selangor = selangor.rename(columns={"adm2_pcode": "pcode", "area_sqkm": "area_km2"})
    return selangor[["district", "pcode", "area_km2", "geometry"]].sort_values("district").reset_index(drop=True)


def grid_points_inside(polygon, step=ERA5_LAND_GRID_STEP_DEGREES):
    min_lon, min_lat, max_lon, max_lat = polygon.bounds
    lons = np.arange(np.floor(min_lon / step), np.ceil(max_lon / step) + 1) * step
    lats = np.arange(np.floor(min_lat / step), np.ceil(max_lat / step) + 1) * step
    grid = [Point(round(lon, 4), round(lat, 4)) for lon in lons for lat in lats]
    return [point for point in grid if polygon.contains(point)]


def farthest_point_sample(points, count, start_near):
    if len(points) <= count:
        return list(points)
    chosen = [min(points, key=start_near.distance)]
    while len(chosen) < count:
        chosen.append(max(points, key=lambda point: min(point.distance(c) for c in chosen)))
    return chosen


def weather_points(districts, per_district=POINTS_PER_DISTRICT):
    rows = []
    for district in districts.itertuples():
        inside_point = district.geometry.representative_point()
        chosen = farthest_point_sample(grid_points_inside(district.geometry), per_district, inside_point)
        if not chosen:
            chosen = [inside_point]
        rows += [{"district": district.district, "lat": round(p.y, 4), "lon": round(p.x, 4)} for p in chosen]
    return pd.DataFrame(rows)


def main():
    districts = load_selangor_districts()
    points = weather_points(districts)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    districts.to_file(DISTRICTS_GEOJSON, driver="GeoJSON")
    points.to_csv(WEATHER_POINTS_CSV, index=False)
    print(districts.drop(columns="geometry").to_string(index=False))
    print(f"\n{len(points)} weather points -> {WEATHER_POINTS_CSV.name}")


if __name__ == "__main__":
    main()
