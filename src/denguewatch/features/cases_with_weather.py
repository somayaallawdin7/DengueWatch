import pandas as pd

from denguewatch.config import PROCESSED_DIR

WEEKLY_CASES_PARQUET = PROCESSED_DIR / "weekly_cases.parquet"
WEEKLY_WEATHER_PARQUET = PROCESSED_DIR / "weekly_weather.parquet"
WEEK_KEY = ["district", "epi_year", "epi_week"]
WEATHER_COLUMNS = ["rainfall_mm", "temperature_mean_c", "temperature_max_c",
                   "temperature_min_c", "humidity_mean_pct"]


def add_weather_lags(weather, lags, columns=WEATHER_COLUMNS):
    weather = weather.sort_values(WEEK_KEY).copy()
    by_district = weather.groupby("district")
    for column in columns:
        for lag in lags:
            weather[f"{column}_lag{lag}"] = by_district[column].shift(lag)
    return weather


def load_cases_with_weather(lags=range(0)):
    cases = pd.read_parquet(WEEKLY_CASES_PARQUET)
    weather = add_weather_lags(pd.read_parquet(WEEKLY_WEATHER_PARQUET), lags)
    table = cases.merge(weather, on=WEEK_KEY, how="left", validate="one_to_one")
    weeks_without_weather = table.loc[table["rainfall_mm"].isna(), WEEK_KEY]
    if not weeks_without_weather.empty:
        raise ValueError(f"case weeks without weather:\n{weeks_without_weather.head()}")
    return table
