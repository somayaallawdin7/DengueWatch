import time
from datetime import date, timedelta

import pandas as pd
import requests

from denguewatch.config import PROCESSED_DIR, WEATHER_RAW_DIR
from denguewatch.epiweek import epi_week_of
from denguewatch.geo.boundaries import WEATHER_POINTS_CSV

API = "https://archive-api.open-meteo.com/v1/archive"
WEEKLY_WEATHER = PROCESSED_DIR / "weekly_weather.parquet"

START = date(2020, 11, 1)
ARCHIVE_DELAY_DAYS = 6

VARIABLES = {
    "rain_mm":   ("precipitation_sum", "era5"),
    "temp_mean": ("temperature_2m_mean", "era5_land"),
    "temp_max":  ("temperature_2m_max", "era5_land"),
    "temp_min":  ("temperature_2m_min", "era5_land"),
    "rh_mean":   ("relative_humidity_2m_mean", "era5_land"),
}

PAUSE_SECONDS = 20
MAX_ATTEMPTS = 4
HEADERS = {"User-Agent": "DengueWatch-research-downloader/0.1 (academic project)"}


def default_end(today=None):
    day = (today or date.today()) - timedelta(days=ARCHIVE_DELAY_DAYS)
    return day - timedelta(days=(day.weekday() - 5) % 7)


def request_params(lat, lon, start, end):
    return {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": ",".join(sorted({v for v, _ in VARIABLES.values()})),
        "models": "era5_land,era5",
        "timezone": "Asia/Kuala_Lumpur",
    }


def parse_response(payload):
    daily = payload["daily"]
    out = pd.DataFrame({"date": pd.to_datetime(daily["time"]).date})
    for ours, (var, model) in VARIABLES.items():
        out[ours] = pd.to_numeric(pd.Series(daily[f"{var}_{model}"]), errors="coerce")
    return out


def fetch_point(session, lat, lon, start, end):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = session.get(API, params=request_params(lat, lon, start, end),
                               headers=HEADERS, timeout=120)
            if resp.status_code == 429:
                raise requests.HTTPError(f"429 quota: {resp.text[:150]}")
            resp.raise_for_status()
            return parse_response(resp.json())
        except requests.RequestException as err:
            if attempt == MAX_ATTEMPTS:
                raise
            wait = 30 * 2 ** (attempt - 1)
            print(f"    attempt {attempt} failed ({err}); retrying in {wait}s")
            time.sleep(wait)


def point_file(lat, lon, start, end):
    return WEATHER_RAW_DIR / f"point_{lat:.2f}_{lon:.2f}_{start}_{end}.csv"


def download_points(points, start, end):
    WEATHER_RAW_DIR.mkdir(parents=True, exist_ok=True)
    frames = []
    with requests.Session() as session:
        for i, p in enumerate(points.itertuples(), 1):
            path = point_file(p.lat, p.lon, start, end)
            if path.exists():
                status = "cached"
            else:
                fetch_point(session, p.lat, p.lon, start, end).to_csv(path, index=False)
                status = "downloaded"
                time.sleep(PAUSE_SECONDS)
            print(f"[{i:2d}/{len(points)}] {status:10s} {p.district:15s} {p.lat}, {p.lon}")
            daily = pd.read_csv(path, parse_dates=["date"])
            frames.append(daily.assign(district=p.district, lat=p.lat, lon=p.lon))
    return pd.concat(frames, ignore_index=True)


def district_daily(point_daily):
    return point_daily.groupby(["district", "date"], as_index=False)[list(VARIABLES)].mean()


def to_epi_weeks(daily):
    d = daily.copy()
    weeks = [epi_week_of(x) for x in pd.to_datetime(d["date"]).dt.date]
    d["epi_year"], d["epi_week"] = zip(*weeks)
    agg = {"rain_mm": "sum", "temp_mean": "mean", "temp_max": "mean",
           "temp_min": "mean", "rh_mean": "mean", "date": "count"}
    w = d.groupby(["district", "epi_year", "epi_week"], as_index=False).agg(agg)
    w = w.rename(columns={"date": "n_days"})
    w = w[w["n_days"] == 7].drop(columns="n_days")
    return w.round({"rain_mm": 1, "temp_mean": 2, "temp_max": 2, "temp_min": 2, "rh_mean": 1})


def main():
    points = pd.read_csv(WEATHER_POINTS_CSV)
    end = default_end()
    print(f"{len(points)} points, {START} to {end}")
    point_daily = download_points(points, START, end)

    missing = point_daily[list(VARIABLES)].isna().mean().mul(100).round(2)
    print("\n% of point-days with no value:\n", missing.to_string())

    weekly = to_epi_weeks(district_daily(point_daily))
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    weekly.to_parquet(WEEKLY_WEATHER, index=False)
    n_weeks = weekly.groupby(["epi_year", "epi_week"]).ngroups
    print(f"\n{len(weekly)} rows = {n_weeks} weeks x {weekly['district'].nunique()} districts -> {WEEKLY_WEATHER.name}")
    print("\nAverage week per district:")
    print(weekly.groupby("district")[list(VARIABLES)].mean().round(1).to_string())


if __name__ == "__main__":
    main()
