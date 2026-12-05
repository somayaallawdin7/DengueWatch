import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from denguewatch.config import ADMIN2_GEOJSON, DISTRICT_PCODES, PROCESSED_DIR, SELANGOR_PCODE

DISTRICTS_GEOJSON = PROCESSED_DIR / "selangor_districts.geojson"
WEATHER_POINTS_CSV = PROCESSED_DIR / "weather_points.csv"

GRID_STEP_DEG = 0.1
POINTS_PER_DISTRICT = 3


def load_selangor_districts(path=ADMIN2_GEOJSON):
    admin2 = gpd.read_file(path)
    sel = admin2[admin2["adm1_pcode"] == SELANGOR_PCODE].copy()
    sel["district"] = sel["adm2_pcode"].map(DISTRICT_PCODES)
    if sel["district"].isna().any() or len(sel) != len(DISTRICT_PCODES):
        raise ValueError(f"unexpected Selangor districts in the map: {list(sel['adm2_pcode'])}")
    sel = sel.rename(columns={"adm2_pcode": "pcode", "area_sqkm": "area_km2"})
    return sel[["district", "pcode", "area_km2", "geometry"]].sort_values("district").reset_index(drop=True)


def grid_points_inside(polygon, step=GRID_STEP_DEG):
    minx, miny, maxx, maxy = polygon.bounds
    xs = np.arange(np.floor(minx / step), np.ceil(maxx / step) + 1) * step
    ys = np.arange(np.floor(miny / step), np.ceil(maxy / step) + 1) * step
    pts = [Point(round(x, 4), round(y, 4)) for x in xs for y in ys]
    return [p for p in pts if polygon.contains(p)]


def spread_out(points, k, start):
    if len(points) <= k:
        return list(points)
    chosen = [min(points, key=start.distance)]
    while len(chosen) < k:
        chosen.append(max(points, key=lambda p: min(p.distance(c) for c in chosen)))
    return chosen


def weather_points(districts, k=POINTS_PER_DISTRICT):
    rows = []
    for d in districts.itertuples():
        centre = d.geometry.representative_point()
        chosen = spread_out(grid_points_inside(d.geometry), k, centre) or [centre]
        rows += [{"district": d.district, "lat": round(p.y, 4), "lon": round(p.x, 4)} for p in chosen]
    return pd.DataFrame(rows)


def main():
    districts = load_selangor_districts()
    points = weather_points(districts)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    districts.to_file(DISTRICTS_GEOJSON, driver="GeoJSON")
    points.to_csv(WEATHER_POINTS_CSV, index=False)
    print(districts.drop(columns="geometry").to_string(index=False))
    print(f"\n{len(points)} weather points -> {WEATHER_POINTS_CSV.name}")
    print(points.groupby("district").size().to_string())


if __name__ == "__main__":
    main()
