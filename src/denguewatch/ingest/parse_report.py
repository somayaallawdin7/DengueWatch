import re
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pdfplumber

from denguewatch.config import SELANGOR_DISTRICTS

_TITLE = re.compile(r"Minggu\s*Epidemiologi\s*(\d{1,2})\s*/\s*(\d{4})", re.IGNORECASE)
_BODY = re.compile(r"minggu\s*epidemiologi\s*\(\s*ME\s*\)\s*(\d{1,2})", re.IGNORECASE)
_WEEK_LABEL = re.compile(r"ME\s*(\d{1,2})\s*/\s*(\d{4})", re.IGNORECASE)

_DISTRICT_NAMES = {d.upper(): d for d in SELANGOR_DISTRICTS}
_STATE_ROW = "SELANGOR"


class ReportParseError(Exception):
    pass


@dataclass(frozen=True)
class EpiWeek:
    year: int
    week: int


def _to_int(cell):
    text = (cell or "").replace(",", "").replace(" ", "").strip()
    if not text.lstrip("-").isdigit():
        raise ReportParseError(f"expected a number, got {cell!r}")
    return int(text)


def epi_week_start(year, week):
    jan4 = date(year, 1, 4)
    days_since_sunday = (jan4.weekday() + 1) % 7
    week1_start = jan4 - timedelta(days=days_since_sunday)
    return week1_start + timedelta(weeks=week - 1)


def weeks_in_year(year):
    return (epi_week_start(year + 1, 1) - epi_week_start(year, 1)).days // 7


def read_title(page_text):
    m = _TITLE.search(page_text)
    if not m:
        raise ReportParseError("title 'Minggu Epidemiologi W/YYYY' not found on page 1")
    return EpiWeek(int(m.group(2)), int(m.group(1)))


def read_body_week(page_text):
    m = _BODY.search(page_text)
    return int(m.group(1)) if m else None


def decide_report_week(title, body_week, header_this, header_cum):
    votes = {"title": title, "table_this_week": header_this, "table_cumulative": header_cum}
    if body_week is not None:
        votes["first_sentence"] = EpiWeek(header_this.year, body_week)

    winner, count = Counter(votes.values()).most_common(1)[0]
    if count < 3:
        raise ReportParseError(f"no majority for report week: {votes}")
    warnings = [f"{where} says {w.week}/{w.year}" for where, w in votes.items() if w != winner]
    return winner, warnings


def find_district_table(tables):
    for table in tables:
        if any(row and row[0] and "DAERAH" in row[0].upper() for row in table):
            return table
    raise ReportParseError("no table with a 'DAERAH' column found on page 1")


def read_header(table):
    for i, row in enumerate(table):
        if row and row[0] and "DAERAH" in row[0].upper():
            labels = [_WEEK_LABEL.search(c or "") for c in row[1:]]
            weeks = [EpiWeek(int(m.group(2)), int(m.group(1))) for m in labels if m]
            if len(weeks) != 4:
                raise ReportParseError(f"expected 4 week labels in header, got {row}")
            return i, weeks
    raise ReportParseError("header row not found")


def parse_report(pdf_path):
    pdf_path = Path(pdf_path)
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[0]
        text = page.extract_text() or ""
        tables = page.extract_tables()

    table = find_district_table(tables)
    header_idx, (prev, this, cum_last, cum_this) = read_header(table)
    report, warnings = decide_report_week(read_title(text), read_body_week(text), this, cum_this)

    expected_last = EpiWeek(report.year - 1, min(report.week, weeks_in_year(report.year - 1)))
    if cum_last != expected_last:
        if cum_last.year == report.year - 1 and cum_this != report and cum_last.week == cum_this.week:
            warnings.append(f"table_cumulative_last_year says {cum_last.week}/{cum_last.year}")
        else:
            raise ReportParseError(
                f"last-year column is {cum_last}, expected {expected_last}")

    week_start = epi_week_start(report.year, report.week)
    week_end = week_start + timedelta(days=6)

    records, state_total = [], None
    for row in table[header_idx + 1:]:
        name = " ".join((row[0] or "").split()).upper()
        if not name:
            continue
        values = dict(
            cases_prev_week=_to_int(row[1]),
            cases_this_week=_to_int(row[2]),
            cum_last_year=_to_int(row[4]),
            cum_this_year=_to_int(row[5]),
        )
        if name == _STATE_ROW:
            state_total = values
        elif name in _DISTRICT_NAMES:
            records.append({"district": _DISTRICT_NAMES[name], **values})
        else:
            raise ReportParseError(f"unknown district name {name!r}")

    df = pd.DataFrame(records)
    if sorted(df["district"]) != sorted(SELANGOR_DISTRICTS):
        raise ReportParseError(f"expected the 9 districts, got {list(df['district'])}")

    if state_total is None:
        raise ReportParseError("SELANGOR total row not found")
    for col, total in state_total.items():
        if df[col].sum() != total:
            raise ReportParseError(f"{col}: districts sum to {df[col].sum()}, state row says {total}")

    df.insert(0, "report_year", report.year)
    df.insert(1, "report_week", report.week)
    df.insert(2, "week_start", week_start)
    df.insert(3, "week_end", week_end)
    df["prev_year"], df["prev_week"] = prev.year, prev.week
    df["warnings"] = "; ".join(warnings)
    df["file"] = pdf_path.name
    return df[["report_year", "report_week", "week_start", "week_end", "district",
               "cases_this_week", "prev_year", "prev_week", "cases_prev_week",
               "cum_this_year", "cum_last_year", "warnings", "file"]]
