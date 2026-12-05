from datetime import date
from pathlib import Path

import pytest

from denguewatch.epiweek import epi_week_start, weeks_in_year
from denguewatch.ingest.parse_report import (
    EpiWeek,
    ReportParseError,
    decide_report_week,
    parse_count,
    parse_report,
    read_first_sentence_week,
    read_title_week,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def report_2025_week_51():
    return parse_report(FIXTURES / "ME51_25.pdf")


def test_nine_districts(report_2025_week_51):
    assert len(report_2025_week_51) == 9
    assert report_2025_week_51["district"].is_unique


def test_report_week_and_dates(report_2025_week_51):
    row = report_2025_week_51.iloc[0]
    assert (row.report_year, row.report_week) == (2025, 51)
    assert row.week_start == date(2025, 12, 14)
    assert row.week_end == date(2025, 12, 20)


def test_petaling_values(report_2025_week_51):
    petaling = report_2025_week_51.set_index("district").loc["Petaling"]
    assert petaling.cases_this_week == 203
    assert petaling.cases_previous_week == 158
    assert petaling.cumulative_this_year == 8568
    assert petaling.cumulative_last_year == 20104


def test_districts_add_up_to_state_row(report_2025_week_51):
    assert report_2025_week_51["cases_this_week"].sum() == 473
    assert report_2025_week_51["cumulative_last_year"].sum() == 59792


def test_previous_week_of_week_1_is_last_years_week_53():
    report = parse_report(FIXTURES / "ME1_26.pdf")
    assert (report.iloc[0].previous_week_year, report.iloc[0].previous_week) == (2025, 53)


def test_old_format_with_wrapped_district_name():
    report = parse_report(FIXTURES / "ME01_2022.pdf")
    assert "Kuala Selangor" in set(report["district"])
    assert (report.iloc[0].report_year, report.iloc[0].report_week) == (2022, 1)
    assert (report.iloc[0].previous_week_year, report.iloc[0].previous_week) == (2021, 52)
    assert report["cases_this_week"].sum() == 454


def test_title_without_spaces():
    text = "Bagi MingguEpidemiologi 7/2026 (Tarikh 08.02.2026 - 14.02.2026)"
    assert read_title_week(text) == EpiWeek(2026, 7)


def test_first_sentence_without_spaces():
    assert read_first_sentence_week("Padamingguepidemiologi(ME)47iaitubagitempoh22November") == 47


def test_epi_week_1_of_2026_starts_4_january():
    assert epi_week_start(2026, 1) == date(2026, 1, 4)


def test_2025_has_53_weeks():
    assert weeks_in_year(2025) == 53
    assert weeks_in_year(2024) == 52
    assert epi_week_start(2025, 53) == date(2025, 12, 28)


def test_stale_title_is_outvoted():
    week, warnings = decide_report_week(EpiWeek(2026, 6), 7, EpiWeek(2026, 7), EpiWeek(2026, 7))
    assert week == EpiWeek(2026, 7)
    assert warnings == ["title says 6/2026"]


def test_wrong_cumulative_label_is_outvoted():
    week, warnings = decide_report_week(EpiWeek(2026, 37), 37, EpiWeek(2026, 37), EpiWeek(2026, 36))
    assert week == EpiWeek(2026, 37)
    assert warnings == ["table_cumulative says 36/2026"]


def test_no_majority_raises():
    with pytest.raises(ReportParseError):
        decide_report_week(EpiWeek(2026, 5), None, EpiWeek(2026, 6), EpiWeek(2026, 7))


def test_parse_count():
    assert parse_count("8,164") == 8164
    with pytest.raises(ReportParseError):
        parse_count("")
