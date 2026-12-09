import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from denguewatch.config import MALAYSIA_DISTRICTS_GEOJSON, DISTRICT_BY_CODE, PROCESSED_DIR, SELANGOR_STATE_CODE

DISTRICTS_GEOJSON = PROCESSED_DIR / "selangor_districts.geojson"
WEATHER_POINTS_CSV = PROCESSED_DIR / "weather_points.csv"

ERA5_LAND_GRID_STEP_DEGREES = 0.1
POINTS_PER_DISTRICT = 3


def load_selangor_districts(geojson_path=MALAYSIA_DISTRICTS_GEOJSON):
    malaysia_districts = gpd.read_file(geojson_path)
    selangor = malaysia_districts[malaysia_districts["adm1_pcode"] == SELANGOR_STATE_CODE].copy()
    selangor["district"] = selangor["adm2_pcode"].map(DISTRICT_BY_CODE)
    if selangor["district"].isna().any() or len(selangor) != len(DISTRICT_BY_CODE):
        raise ValueError(f"unexpected Selangor districts in the map: {list(selangor['adm2_pcode'])}")
    selangor = selangor.rename(columns={"adm2_pcode": "district_code", "area_sqkm": "area_km2"})
    selangor = selangor[["district", "district_code", "area_km2", "geometry"]]
    return selangor.sort_values("district").reset_index(drop=True)


def grid_points_inside(polygon, grid_step=ERA5_LAND_GRID_STEP_DEGREES):
    west, south, east, north = polygon.bounds
    longitudes = np.arange(np.floor(west / grid_step), np.ceil(east / grid_step) + 1) * grid_step
    latitudes = np.arange(np.floor(south / grid_step), np.ceil(north / grid_step) + 1) * grid_step
    grid = [Point(round(longitude, 4), round(latitude, 4)) for longitude in longitudes for latitude in latitudes]
    return [point for point in grid if polygon.contains(point)]


def farthest_point_sample(points, count, start_near):
    if len(points) <= count:
        return list(points)
    chosen = [min(points, key=start_near.distance)]
    while len(chosen) < count:
        chosen.append(max(points, key=lambda point: min(point.distance(other) for other in chosen)))
    return chosen


def weather_points(districts, per_district=POINTS_PER_DISTRICT):
    rows = []
    for district in districts.itertuples():
        inside_point = district.geometry.representative_point()
        chosen = farthest_point_sample(grid_points_inside(district.geometry), per_district, inside_point)
        if not chosen:
            chosen = [inside_point]
        for point in chosen:
            rows.append({"district": district.district, "latitude": round(point.y, 4), "longitude": round(point.x, 4)})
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
