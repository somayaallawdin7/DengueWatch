from datetime import date
from pathlib import Path

import pytest

from denguewatch.ingest.parse_report import (
    EpiWeek,
    ReportParseError,
    _to_int,
    decide_report_week,
    epi_week_start,
    weeks_in_year,
    parse_report,
    read_body_week,
    read_title,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def me51_25():
    return parse_report(FIXTURES / "ME51_25.pdf")


def test_nine_districts(me51_25):
    assert len(me51_25) == 9
    assert me51_25["district"].is_unique


def test_report_week_and_dates(me51_25):
    row = me51_25.iloc[0]
    assert (row.report_year, row.report_week) == (2025, 51)
    assert row.week_start == date(2025, 12, 14)
    assert row.week_end == date(2025, 12, 20)


def test_known_values_petaling(me51_25):
    p = me51_25.set_index("district").loc["Petaling"]
    assert p.cases_this_week == 203
    assert p.cases_prev_week == 158
    assert p.cum_this_year == 8568
    assert p.cum_last_year == 20104


def test_state_totals_match_report(me51_25):
    assert me51_25["cases_this_week"].sum() == 473
    assert me51_25["cum_last_year"].sum() == 59792


def test_week_1_previous_week_is_last_year_week_53():
    df = parse_report(FIXTURES / "ME1_26.pdf")
    assert (df.iloc[0].prev_year, df.iloc[0].prev_week) == (2025, 53)


def test_title_parsing_without_spaces():
    assert read_title("Bagi MingguEpidemiologi 7/2026 (Tarikh 08.02.2026 - 14.02.2026)") == EpiWeek(2026, 7)


def test_body_week_without_spaces():
    assert read_body_week("Padamingguepidemiologi(ME)47iaitubagitempoh22November") == 47


def test_epi_week_1_of_2026_starts_4_january():
    assert epi_week_start(2026, 1) == date(2026, 1, 4)


def test_2025_has_53_weeks():
    assert epi_week_start(2025, 53) == date(2025, 12, 28)


def test_weeks_in_year():
    assert weeks_in_year(2025) == 53
    assert weeks_in_year(2024) == 52


def test_epi_week_matches_report_dates():
    assert epi_week_start(2025, 51) == date(2025, 12, 14)


def test_stale_title_is_outvoted():
    week, warnings = decide_report_week(
        title=EpiWeek(2026, 6), body_week=7,
        header_this=EpiWeek(2026, 7), header_cum=EpiWeek(2026, 7))
    assert week == EpiWeek(2026, 7)
    assert warnings == ["title says 6/2026"]


def test_wrong_cumulative_label_is_outvoted():
    week, warnings = decide_report_week(
        title=EpiWeek(2026, 37), body_week=37,
        header_this=EpiWeek(2026, 37), header_cum=EpiWeek(2026, 36))
    assert week == EpiWeek(2026, 37)
    assert warnings == ["table_cumulative says 36/2026"]


def test_no_majority_raises():
    with pytest.raises(ReportParseError):
        decide_report_week(EpiWeek(2026, 5), None, EpiWeek(2026, 6), EpiWeek(2026, 7))


def test_old_format_with_wrapped_district_name():
    df = parse_report(FIXTURES / "ME01_2022.pdf")
    assert "Kuala Selangor" in set(df["district"])
    assert (df.iloc[0].report_year, df.iloc[0].report_week) == (2022, 1)
    assert (df.iloc[0].prev_year, df.iloc[0].prev_week) == (2021, 52)
    assert df["cases_this_week"].sum() == 454


def test_to_int_rejects_empty_cell():
    assert _to_int("8,164") == 8164
    with pytest.raises(ReportParseError):
        _to_int("")
