from datetime import date, timedelta

import pandas as pd
from shapely.geometry import Point, box

from denguewatch.epiweek import epi_week_of
from denguewatch.geo.boundaries import farthest_point_sample, grid_points_inside
from denguewatch.ingest.build_weekly_weather import default_end_date, parse_daily_response, to_epi_weeks


def test_epi_week_of_around_new_year():
    assert epi_week_of(date(2026, 1, 3)) == (2025, 53)
    assert epi_week_of(date(2026, 1, 4)) == (2026, 1)
    assert epi_week_of(date(2023, 12, 31)) == (2024, 1)


def test_grid_points_inside_a_square():
    square = box(101.05, 3.05, 101.35, 3.25)
    points = grid_points_inside(square)
    assert len(points) == 6
    assert all(square.contains(point) for point in points)


def test_farthest_point_sample_starts_central_then_spreads():
    grid = [Point(longitude, latitude) for longitude in range(5) for latitude in range(5)]
    chosen = farthest_point_sample(grid, 3, start_near=Point(2, 2))
    assert chosen[0] == Point(2, 2)
    assert all(point.distance(Point(2, 2)) > 2 for point in chosen[1:])


def test_farthest_point_sample_keeps_all_when_few():
    assert len(farthest_point_sample([Point(0, 0), Point(1, 1)], 3, start_near=Point(0, 0))) == 2


def test_rain_from_era5_and_temperature_from_era5_land():
    payload = {"daily": {
        "time": ["2024-01-01"],
        "precipitation_sum_era5": [4.8], "precipitation_sum_era5_land": [None],
        "temperature_2m_mean_era5_land": [26.4], "temperature_2m_mean_era5": [27.0],
        "temperature_2m_max_era5_land": [30.8], "temperature_2m_min_era5_land": [23.6],
        "relative_humidity_2m_mean_era5_land": [89],
    }}
    row = parse_daily_response(payload).iloc[0]
    assert row.rainfall_mm == 4.8
    assert row.temperature_mean_c == 26.4
    assert row.humidity_mean_pct == 89


def daily_weather(first_day, days, rainfall=1.0, temperature=27.0):
    return pd.DataFrame({
        "district": "Petaling",
        "date": [first_day + timedelta(days=day_number) for day_number in range(days)],
        "rainfall_mm": rainfall,
        "temperature_mean_c": temperature,
        "temperature_max_c": temperature + 4,
        "temperature_min_c": temperature - 4,
        "humidity_mean_pct": 85.0,
    })


def test_weekly_rain_is_summed_and_temperature_averaged():
    weekly = to_epi_weeks(daily_weather(date(2026, 1, 4), 7, rainfall=2.0))
    assert len(weekly) == 1
    row = weekly.iloc[0]
    assert (row.epi_year, row.epi_week) == (2026, 1)
    assert row.rainfall_mm == 14.0
    assert row.temperature_mean_c == 27.0


def test_incomplete_week_is_dropped():
    weekly = to_epi_weeks(daily_weather(date(2026, 1, 4), 10))
    assert list(weekly["epi_week"]) == [1]


def test_default_end_date_is_a_saturday_at_least_six_days_back():
    end = default_end_date(today=date(2026, 12, 5))
    assert end.weekday() == 5
    assert end <= date(2026, 11, 29)
