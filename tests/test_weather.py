from datetime import date, timedelta

import pandas as pd
from shapely.geometry import Point, box

from denguewatch.epiweek import epi_week_of
from denguewatch.geo.boundaries import grid_points_inside, spread_out
from denguewatch.ingest.weather import default_end, parse_response, to_epi_weeks


def test_epi_week_of_around_new_year():
    assert epi_week_of(date(2026, 1, 3)) == (2025, 53)
    assert epi_week_of(date(2026, 1, 4)) == (2026, 1)
    assert epi_week_of(date(2023, 12, 31)) == (2024, 1)


def test_grid_points_inside_a_square():
    square = box(101.05, 3.05, 101.35, 3.25)
    pts = grid_points_inside(square)
    assert len(pts) == 6
    assert all(square.contains(p) for p in pts)


def test_spread_out_picks_far_apart_corners():
    grid = [Point(x, y) for x in range(5) for y in range(5)]
    chosen = spread_out(grid, 3, start=Point(2, 2))
    assert chosen[0] == Point(2, 2)
    assert all(p.distance(Point(2, 2)) > 2 for p in chosen[1:])


def test_spread_out_keeps_all_when_few():
    assert len(spread_out([Point(0, 0), Point(1, 1)], 3, start=Point(0, 0))) == 2


def test_parse_response_takes_rain_from_era5_and_temperature_from_era5_land():
    payload = {"daily": {
        "time": ["2024-01-01"],
        "precipitation_sum_era5": [4.8], "precipitation_sum_era5_land": [None],
        "temperature_2m_mean_era5_land": [26.4], "temperature_2m_mean_era5": [27.0],
        "temperature_2m_max_era5_land": [30.8], "temperature_2m_min_era5_land": [23.6],
        "relative_humidity_2m_mean_era5_land": [89],
    }}
    row = parse_response(payload).iloc[0]
    assert row.rain_mm == 4.8 and row.temp_mean == 26.4 and row.rh_mean == 89


def daily_rows(first_day, n, rain=1.0, temp=27.0):
    return pd.DataFrame({
        "district": "Petaling",
        "date": [first_day + timedelta(days=i) for i in range(n)],
        "rain_mm": rain, "temp_mean": temp, "temp_max": temp + 4,
        "temp_min": temp - 4, "rh_mean": 85.0,
    })


def test_weekly_rain_is_summed_and_temperature_averaged():
    w = to_epi_weeks(daily_rows(date(2026, 1, 4), 7, rain=2.0))
    assert len(w) == 1
    row = w.iloc[0]
    assert (row.epi_year, row.epi_week) == (2026, 1)
    assert row.rain_mm == 14.0 and row.temp_mean == 27.0


def test_incomplete_week_is_dropped():
    w = to_epi_weeks(daily_rows(date(2026, 1, 4), 10))
    assert list(w.epi_week) == [1]


def test_default_end_is_a_saturday_far_enough_back():
    end = default_end(today=date(2026, 12, 5))
    assert end.weekday() == 5
    assert end <= date(2026, 12, 5) - timedelta(days=6)
