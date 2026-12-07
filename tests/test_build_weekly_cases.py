import pandas as pd
import pytest

from denguewatch.config import SELANGOR_DISTRICTS
from denguewatch.ingest.build_weekly_cases import (
    ConflictingReportsError,
    build_weekly_cases,
    consecutive_runs,
    drop_duplicate_reports,
    epi_weeks_between,
)


def report_row(year, week, this_week, previous_week, cumulative_this_year, cumulative_last_year,
               source_file=None, district="Petaling"):
    return {
        "report_year": year, "report_week": week, "district": district,
        "cases_this_week": this_week,
        "previous_week_year": year, "previous_week": week - 1, "cases_previous_week": previous_week,
        "cumulative_this_year": cumulative_this_year, "cumulative_last_year": cumulative_last_year,
        "source_file": source_file or f"{year}_{week}.pdf",
    }


def cases_and_count_source(weekly, year, week, district="Petaling"):
    row = weekly[(weekly["district"] == district) & (weekly["epi_year"] == year) & (weekly["epi_week"] == week)]
    return row.iloc[0]["cases"], row.iloc[0]["count_source"]


def test_direct_count_wins_over_previous_week_column():
    reports = pd.DataFrame([report_row(2026, 2, 10, 5, 15, 0), report_row(2026, 3, 7, 11, 23, 0)])
    weekly = build_weekly_cases(reports, first_week=(2026, 1))
    assert cases_and_count_source(weekly, 2026, 2) == (10, "direct")
    assert cases_and_count_source(weekly, 2026, 1) == (5, "previous_week")


def test_last_year_filled_from_cumulative_difference():
    reports = pd.DataFrame([report_row(2026, 1, 1, 0, 1, 4), report_row(2026, 2, 2, 1, 3, 9)])
    weekly = build_weekly_cases(reports, first_week=(2025, 1))
    assert cases_and_count_source(weekly, 2025, 1) == (4, "cumulative_difference")
    assert cases_and_count_source(weekly, 2025, 2) == (5, "cumulative_difference")


def test_unknown_week_stays_missing():
    reports = pd.DataFrame([report_row(2026, 5, 10, 8, 50, 0)])
    weekly = build_weekly_cases(reports, first_week=(2026, 1))
    cases, source = cases_and_count_source(weekly, 2026, 2)
    assert pd.isna(cases) and pd.isna(source)
    assert len(weekly) == 5 * len(SELANGOR_DISTRICTS)


def test_falling_cumulative_is_not_a_negative_count():
    reports = pd.DataFrame([report_row(2026, 46, 0, 0, 0, 171), report_row(2026, 47, 0, 0, 0, 166)])
    weekly = build_weekly_cases(reports, first_week=(2025, 46))
    assert pd.isna(cases_and_count_source(weekly, 2025, 47)[0])


def test_identical_duplicate_files_are_merged():
    reports = pd.DataFrame([report_row(2021, 50, 64, 60, 2696, 0, source_file="a.pdf"),
                            report_row(2021, 50, 64, 60, 2696, 0, source_file="b.pdf")])
    assert len(drop_duplicate_reports(reports)) == 1


def test_conflicting_duplicate_files_raise():
    reports = pd.DataFrame([report_row(2021, 50, 64, 60, 2696, 0, source_file="a.pdf"),
                            report_row(2021, 50, 99, 60, 2696, 0, source_file="b.pdf")])
    with pytest.raises(ConflictingReportsError):
        drop_duplicate_reports(reports)


def test_calendar_crosses_53_week_year():
    assert epi_weeks_between((2025, 52), (2026, 1)) == [(2025, 52), (2025, 53), (2026, 1)]


def test_consecutive_runs():
    assert consecutive_runs([10, 4, 8, 9]) == [(4, 4), (8, 10)]
