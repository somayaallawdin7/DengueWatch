import pandas as pd

from denguewatch.epiweek import weeks_in_year

WEEK_KEY = ["district", "epi_year", "epi_week"]
BASELINE_MODELS = ["same_as_latest_week", "average_of_last_4_weeks", "same_week_last_year"]


def same_week_last_year(weekly_cases):
    last_year = weekly_cases["epi_year"] - 1
    last_year_week = [min(week, weeks_in_year(year)) for year, week in zip(last_year, weekly_cases["epi_week"])]
    cases_by_week = weekly_cases.set_index(WEEK_KEY)["cases"]
    keys = list(zip(weekly_cases["district"], last_year, last_year_week))
    return pd.Series(cases_by_week.reindex(keys).to_numpy(dtype=float), index=weekly_cases.index)


def baseline_forecasts(weekly_cases, weeks_ahead):
    weekly = weekly_cases.sort_values(WEEK_KEY).reset_index(drop=True)
    cases = weekly["cases"].astype(float)
    cases_by_district = cases.groupby(weekly["district"])
    four_week_average = cases_by_district.transform(lambda series: series.rolling(4, min_periods=1).mean())

    forecasts = weekly[WEEK_KEY].copy()
    forecasts["weeks_ahead"] = weeks_ahead
    forecasts["actual_cases"] = cases
    forecasts["latest_week_cases"] = cases_by_district.shift(weeks_ahead)
    latest_week_known = forecasts["latest_week_cases"].notna()

    forecasts["same_as_latest_week"] = forecasts["latest_week_cases"]
    forecasts["average_of_last_4_weeks"] = (four_week_average.groupby(weekly["district"])
                                            .shift(weeks_ahead).where(latest_week_known))
    forecasts["same_week_last_year"] = same_week_last_year(weekly).where(latest_week_known)
    return forecasts
