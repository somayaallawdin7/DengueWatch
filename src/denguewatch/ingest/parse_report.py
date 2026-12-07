import re
from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pandas as pd
import pdfplumber

from denguewatch.config import SELANGOR_DISTRICTS
from denguewatch.epiweek import epi_week_start, weeks_in_year

TITLE_PATTERN = re.compile(r"Minggu\s*Epidemiologi\s*(\d{1,2})\s*/\s*(\d{4})", re.IGNORECASE)
FIRST_SENTENCE_PATTERN = re.compile(r"minggu\s*epidemiologi\s*\(\s*ME\s*\)\s*(\d{1,2})", re.IGNORECASE)
WEEK_LABEL_PATTERN = re.compile(r"ME\s*(\d{1,2})\s*/\s*(\d{4})", re.IGNORECASE)

DISTRICT_BY_UPPER_NAME = {name.upper(): name for name in SELANGOR_DISTRICTS}
STATE_TOTAL_ROW = "SELANGOR"

OUTPUT_COLUMNS = [
    "report_year", "report_week", "week_start", "week_end", "district",
    "cases_this_week", "previous_week_year", "previous_week", "cases_previous_week",
    "cumulative_this_year", "cumulative_last_year", "warnings", "source_file",
]


class ReportParseError(Exception):
    pass


@dataclass(frozen=True)
class EpiWeek:
    year: int
    week: int


def parse_count(cell):
    text = (cell or "").replace(",", "").replace(" ", "").strip()
    if not text.lstrip("-").isdigit():
        raise ReportParseError(f"expected a number, got {cell!r}")
    return int(text)


def read_title_week(page_text):
    match = TITLE_PATTERN.search(page_text)
    if not match:
        raise ReportParseError("title 'Minggu Epidemiologi W/YYYY' not found on page 1")
    return EpiWeek(int(match.group(2)), int(match.group(1)))


def read_first_sentence_week(page_text):
    match = FIRST_SENTENCE_PATTERN.search(page_text)
    return int(match.group(1)) if match else None


def decide_report_week(title_week, first_sentence_week, this_week_label, cumulative_label):
    votes = {"title": title_week, "table_this_week": this_week_label, "table_cumulative": cumulative_label}
    if first_sentence_week is not None:
        votes["first_sentence"] = EpiWeek(this_week_label.year, first_sentence_week)

    winner, vote_count = Counter(votes.values()).most_common(1)[0]
    if vote_count < 3:
        raise ReportParseError(f"no majority for report week: {votes}")
    warnings = [f"{place} says {week.week}/{week.year}" for place, week in votes.items() if week != winner]
    return winner, warnings


def find_district_table(tables):
    for table in tables:
        if any(row and row[0] and "DAERAH" in row[0].upper() for row in table):
            return table
    raise ReportParseError("no table with a 'DAERAH' column found on page 1")


def read_header(table):
    for row_index, row in enumerate(table):
        if row and row[0] and "DAERAH" in row[0].upper():
            matches = [WEEK_LABEL_PATTERN.search(cell or "") for cell in row[1:]]
            labels = [EpiWeek(int(match.group(2)), int(match.group(1))) for match in matches if match]
            if len(labels) != 4:
                raise ReportParseError(f"expected 4 week labels in header, got {row}")
            return row_index, labels
    raise ReportParseError("header row not found")


def expected_last_year_label(report_week):
    last_year = report_week.year - 1
    return EpiWeek(last_year, min(report_week.week, weeks_in_year(last_year)))


def parse_report(pdf_path):
    pdf_path = Path(pdf_path)
    with pdfplumber.open(pdf_path) as pdf:
        first_page = pdf.pages[0]
        page_text = first_page.extract_text() or ""
        tables = first_page.extract_tables()

    table = find_district_table(tables)
    header_index, (previous_label, this_label, cumulative_last_label, cumulative_this_label) = read_header(table)
    report_week, warnings = decide_report_week(read_title_week(page_text), read_first_sentence_week(page_text),
                                               this_label, cumulative_this_label)

    expected_last = expected_last_year_label(report_week)
    if cumulative_last_label != expected_last:
        same_typo = (cumulative_this_label != report_week
                     and cumulative_last_label == EpiWeek(expected_last.year, cumulative_this_label.week))
        if not same_typo:
            raise ReportParseError(f"last-year column is {cumulative_last_label}, expected {expected_last}")
        warnings.append(f"table_cumulative_last_year says {cumulative_last_label.week}/{cumulative_last_label.year}")

    district_rows, state_totals = [], None
    for row in table[header_index + 1:]:
        name = " ".join((row[0] or "").split()).upper()
        if not name:
            continue
        counts = {
            "cases_previous_week": parse_count(row[1]),
            "cases_this_week": parse_count(row[2]),
            "cumulative_last_year": parse_count(row[4]),
            "cumulative_this_year": parse_count(row[5]),
        }
        if name == STATE_TOTAL_ROW:
            state_totals = counts
        elif name in DISTRICT_BY_UPPER_NAME:
            district_rows.append({"district": DISTRICT_BY_UPPER_NAME[name], **counts})
        else:
            raise ReportParseError(f"unknown district name {name!r}")

    report = pd.DataFrame(district_rows)
    if sorted(report["district"]) != sorted(SELANGOR_DISTRICTS):
        raise ReportParseError(f"expected the 9 districts, got {list(report['district'])}")
    if state_totals is None:
        raise ReportParseError("SELANGOR total row not found")
    for column, state_total in state_totals.items():
        if report[column].sum() != state_total:
            raise ReportParseError(f"{column}: districts sum to {report[column].sum()}, state row says {state_total}")

    week_start = epi_week_start(report_week.year, report_week.week)
    report["report_year"] = report_week.year
    report["report_week"] = report_week.week
    report["week_start"] = week_start
    report["week_end"] = week_start + timedelta(days=6)
    report["previous_week_year"] = previous_label.year
    report["previous_week"] = previous_label.week
    report["warnings"] = "; ".join(warnings)
    report["source_file"] = pdf_path.name
    return report[OUTPUT_COLUMNS]
