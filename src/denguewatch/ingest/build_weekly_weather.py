import time
from datetime import date, timedelta

import pandas as pd
import requests

from denguewatch.config import PROCESSED_DIR, WEATHER_RAW_DIR
from denguewatch.epiweek import epi_week_of
from denguewatch.geo.boundaries import WEATHER_POINTS_CSV

ARCHIVE_API_URL = "https://archive-api.open-meteo.com/v1/archive"
WEEKLY_WEATHER_PARQUET = PROCESSED_DIR / "weekly_weather.parquet"

START_DATE = date(2020, 11, 1)
ARCHIVE_DELAY_DAYS = 6
PAUSE_BETWEEN_REQUESTS_SECONDS = 20
MAX_ATTEMPTS = 4
HEADERS = {"User-Agent": "DengueWatch-research-downloader/0.1 (academic project)"}

WEATHER_VARIABLES = {
    "rainfall_mm": ("precipitation_sum", "era5"),
    "temperature_mean_c": ("temperature_2m_mean", "era5_land"),
    "temperature_max_c": ("temperature_2m_max", "era5_land"),
    "temperature_min_c": ("temperature_2m_min", "era5_land"),
    "humidity_mean_pct": ("relative_humidity_2m_mean", "era5_land"),
}
WEEKLY_AGGREGATION = {
    "rainfall_mm": "sum",
    "temperature_mean_c": "mean",
    "temperature_max_c": "mean",
    "temperature_min_c": "mean",
    "humidity_mean_pct": "mean",
}


def default_end_date(today=None):
    if today is None:
        today = date.today()
    end = today - timedelta(days=ARCHIVE_DELAY_DAYS)
    while end.weekday() != 5:
        end -= timedelta(days=1)
    return end


def request_params(latitude, longitude, start, end):
    return {
        "latitude": latitude,
        "longitude": longitude,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "daily": ",".join(sorted({variable for variable, model in WEATHER_VARIABLES.values()})),
        "models": "era5_land,era5",
        "timezone": "Asia/Kuala_Lumpur",
    }


def parse_daily_response(payload):
    daily = payload["daily"]
    weather = pd.DataFrame({"date": pd.to_datetime(daily["time"]).date})
    for column, (variable, model) in WEATHER_VARIABLES.items():
        weather[column] = pd.to_numeric(pd.Series(daily[f"{variable}_{model}"]), errors="coerce")
    return weather


def fetch_point(session, latitude, longitude, start, end):
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(ARCHIVE_API_URL, params=request_params(latitude, longitude, start, end),
                                   headers=HEADERS, timeout=120)
            if response.status_code == 429:
                raise requests.HTTPError(f"429 quota exceeded: {response.text[:150]}")
            response.raise_for_status()
            return parse_daily_response(response.json())
        except requests.RequestException as error:
            if attempt == MAX_ATTEMPTS:
                raise
            wait_seconds = 30 * 2 ** (attempt - 1)
            print(f"    attempt {attempt} failed ({error}); retrying in {wait_seconds}s")
            time.sleep(wait_seconds)


def point_csv_path(latitude, longitude, start, end):
    return WEATHER_RAW_DIR / f"point_{latitude:.2f}_{longitude:.2f}_{start}_{end}.csv"


def download_points(points, start, end):
    WEATHER_RAW_DIR.mkdir(parents=True, exist_ok=True)
    point_tables = []
    with requests.Session() as session:
        for position, point in enumerate(points.itertuples(), 1):
            csv_path = point_csv_path(point.latitude, point.longitude, start, end)
            if csv_path.exists():
                status = "cached"
            else:
                fetch_point(session, point.latitude, point.longitude, start, end).to_csv(csv_path, index=False)
                status = "downloaded"
                time.sleep(PAUSE_BETWEEN_REQUESTS_SECONDS)
            print(f"[{position}/{len(points)}]", status, point.district, point.latitude, point.longitude)
            daily = pd.read_csv(csv_path, parse_dates=["date"])
            daily["district"] = point.district
            daily["latitude"] = point.latitude
            daily["longitude"] = point.longitude
            point_tables.append(daily)
    return pd.concat(point_tables, ignore_index=True)


def district_daily_means(point_daily):
    return point_daily.groupby(["district", "date"], as_index=False)[list(WEATHER_VARIABLES)].mean()


def to_epi_weeks(daily):
    daily = daily.copy()
    epi_weeks = [epi_week_of(day) for day in pd.to_datetime(daily["date"]).dt.date]
    daily["epi_year"] = [year for year, week in epi_weeks]
    daily["epi_week"] = [week for year, week in epi_weeks]

    by_week = daily.groupby(["district", "epi_year", "epi_week"])
    weekly = by_week.agg(WEEKLY_AGGREGATION)
    weekly["days"] = by_week["date"].count()
    weekly = weekly[weekly["days"] == 7].drop(columns="days").reset_index()
    return weekly.round({"rainfall_mm": 1, "temperature_mean_c": 2, "temperature_max_c": 2,
                         "temperature_min_c": 2, "humidity_mean_pct": 1})


def main():
    points = pd.read_csv(WEATHER_POINTS_CSV)
    end_date = default_end_date()
    print(f"{len(points)} points, {START_DATE} to {end_date}")
    point_daily = download_points(points, START_DATE, end_date)

    missing_pct = point_daily[list(WEATHER_VARIABLES)].isna().mean().mul(100).round(2)
    print("\n% of point-days with no value:\n", missing_pct.to_string())

    weekly = to_epi_weeks(district_daily_means(point_daily))
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    weekly.to_parquet(WEEKLY_WEATHER_PARQUET, index=False)

    week_count = weekly.groupby(["epi_year", "epi_week"]).ngroups
    print(f"\n{len(weekly)} rows = {week_count} weeks x {weekly['district'].nunique()} districts "
          f"-> {WEEKLY_WEATHER_PARQUET.name}")
    print("\nAverage week per district:")
    print(weekly.groupby("district")[list(WEATHER_VARIABLES)].mean().round(1).to_string())


if __name__ == "__main__":
    main()
