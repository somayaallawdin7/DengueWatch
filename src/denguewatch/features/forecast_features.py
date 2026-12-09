import numpy as np
import pandas as pd

WEEK_KEY = ["district", "epi_year", "epi_week"]

RECENT_WEEK_COLUMNS = {
    0: "latest_week_vs_average",
    1: "one_week_before_vs_average",
    2: "two_weeks_before_vs_average",
    3: "three_weeks_before_vs_average",
}
FEATURE_COLUMNS = [
    "district",
    "log_average_last_4_weeks",
    "latest_week_vs_average",
    "one_week_before_vs_average",
    "two_weeks_before_vs_average",
    "three_weeks_before_vs_average",
    "last_8_weeks_vs_last_4_weeks",
    "last_52_weeks_vs_last_4_weeks",
    "target_week_of_year",
    "rainfall_last_4_weeks_mm",
    "rainfall_4_weeks_before_that_mm",
    "humidity_last_4_weeks_pct",
    "humidity_4_weeks_before_that_pct",
    "temperature_last_4_weeks_c",
    "newly_cleared_share_pct",
]
CLEARED_LAND_FILL_WEEKS = 3


def weather_summaries(weekly_weather):
    weather = weekly_weather.sort_values(WEEK_KEY).reset_index(drop=True)
    by_district = weather.groupby("district")

    summaries = weather[WEEK_KEY].copy()
    summaries["rainfall_last_4_weeks_mm"] = by_district["rainfall_mm"].transform(
        lambda values: values.rolling(4).sum())
    summaries["humidity_last_4_weeks_pct"] = by_district["humidity_mean_pct"].transform(
        lambda values: values.rolling(4).mean())
    summaries["temperature_last_4_weeks_c"] = by_district["temperature_mean_c"].transform(
        lambda values: values.rolling(4).mean())

    by_district = summaries.groupby("district")
    summaries["rainfall_4_weeks_before_that_mm"] = by_district["rainfall_last_4_weeks_mm"].shift(4)
    summaries["humidity_4_weeks_before_that_pct"] = by_district["humidity_last_4_weeks_pct"].shift(4)
    return summaries


def latest_cleared_land(weekly_cases, cleared_land):
    weekly = weekly_cases.sort_values(WEEK_KEY).reset_index(drop=True)
    if cleared_land is None:
        return pd.Series(np.nan, index=weekly.index)
    measured = weekly[WEEK_KEY].merge(cleared_land[WEEK_KEY + ["newly_cleared_share_pct"]], on=WEEK_KEY, how="left")
    return measured.groupby("district")["newly_cleared_share_pct"].ffill(limit=CLEARED_LAND_FILL_WEEKS)


def forecast_table(weekly_cases, weekly_weather, weeks_ahead, cleared_land=None):
    weekly = weekly_cases.sort_values(WEEK_KEY).reset_index(drop=True)
    cases = weekly["cases"].astype(float)
    district = weekly["district"]

    def average_of_last(weeks, min_weeks):
        return cases.groupby(district).transform(lambda values: values.rolling(weeks, min_periods=min_weeks).mean())

    log_cases = np.log1p(cases)
    log_average_4 = np.log1p(average_of_last(4, 1))

    table = weekly[WEEK_KEY].rename(columns={"epi_year": "forecast_year", "epi_week": "forecast_week"})
    table["week_index"] = table.groupby("district").cumcount()
    table["weeks_ahead"] = weeks_ahead
    table["log_average_last_4_weeks"] = log_average_4
    for weeks_back, column in RECENT_WEEK_COLUMNS.items():
        table[column] = log_cases.groupby(district).shift(weeks_back) - log_average_4
    table["last_8_weeks_vs_last_4_weeks"] = np.log1p(average_of_last(8, 4)) - log_average_4
    table["last_52_weeks_vs_last_4_weeks"] = np.log1p(average_of_last(52, 26)) - log_average_4

    table["epi_year"] = weekly.groupby("district")["epi_year"].shift(-weeks_ahead).astype("Int64")
    table["epi_week"] = weekly.groupby("district")["epi_week"].shift(-weeks_ahead).astype("Int64")
    table["target_week_of_year"] = table["epi_week"]
    table["newly_cleared_share_pct"] = latest_cleared_land(weekly, cleared_land)
    table["latest_week_cases"] = cases
    table["actual_cases"] = cases.groupby(district).shift(-weeks_ahead)
    table["target_change"] = np.log1p(table["actual_cases"]) - log_average_4

    weather = weather_summaries(weekly_weather).rename(
        columns={"epi_year": "forecast_year", "epi_week": "forecast_week"})
    table = table.merge(weather, on=["district", "forecast_year", "forecast_week"], how="left", validate="one_to_one")
    table["district"] = table["district"].astype("category")
    return table
