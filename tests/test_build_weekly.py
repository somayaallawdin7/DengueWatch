import pandas as pd
import pytest

from denguewatch.config import SELANGOR_DISTRICTS
from denguewatch.ingest.build_weekly import (
    BuildError,
    build_weekly,
    drop_duplicate_reports,
    epi_weeks_between,
)


def report(year, week, this, prev, cum_this, cum_last, file=None, district="Petaling"):
    return dict(report_year=year, report_week=week, district=district,
                cases_this_week=this, prev_year=year, prev_week=week - 1,
                cases_prev_week=prev, cum_this_year=cum_this, cum_last_year=cum_last,
                file=file or f"{year}_{week}.pdf")


def cases(weekly, year, week, district="Petaling"):
    row = weekly[(weekly.district == district) & (weekly.epi_year == year) & (weekly.epi_week == week)]
    return row.iloc[0]["cases"], row.iloc[0]["source"]


def test_direct_wins_over_prev_week():
    r = pd.DataFrame([report(2026, 2, 10, 5, 15, 0), report(2026, 3, 7, 11, 23, 0)])
    w = build_weekly(r, first=(2026, 1))
    assert cases(w, 2026, 2) == (10, "direct")
    assert cases(w, 2026, 1) == (5, "prev_week")


def test_cumulative_diff_fills_last_year():
    r = pd.DataFrame([report(2026, 1, 1, 0, 1, 4), report(2026, 2, 2, 1, 3, 9)])
    w = build_weekly(r, first=(2025, 1))
    assert cases(w, 2025, 1) == (4, "cumulative_diff")
    assert cases(w, 2025, 2) == (5, "cumulative_diff")


def test_unknown_week_stays_nan():
    r = pd.DataFrame([report(2026, 5, 10, 8, 50, 0)])
    w = build_weekly(r, first=(2026, 1))
    value, source = cases(w, 2026, 2)
    assert pd.isna(value) and pd.isna(source)
    assert len(w) == 5 * len(SELANGOR_DISTRICTS)


def test_negative_cumulative_diff_is_not_used():
    r = pd.DataFrame([report(2026, 46, 0, 0, 0, 171), report(2026, 47, 0, 0, 0, 166)])
    w = build_weekly(r, first=(2025, 46))
    assert pd.isna(cases(w, 2025, 47)[0])


def test_identical_duplicate_files_are_merged():
    r = pd.DataFrame([report(2021, 50, 64, 60, 2696, 0, file="a.pdf"),
                      report(2021, 50, 64, 60, 2696, 0, file="b.pdf")])
    assert len(drop_duplicate_reports(r)) == 1


def test_conflicting_duplicate_files_raise():
    r = pd.DataFrame([report(2021, 50, 64, 60, 2696, 0, file="a.pdf"),
                      report(2021, 50, 99, 60, 2696, 0, file="b.pdf")])
    with pytest.raises(BuildError):
        drop_duplicate_reports(r)


def test_calendar_crosses_53_week_year():
    weeks = epi_weeks_between((2025, 52), (2026, 1))
    assert weeks == [(2025, 52), (2025, 53), (2026, 1)]
