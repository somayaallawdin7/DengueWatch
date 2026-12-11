import time
from datetime import date, timedelta

import pandas as pd
import requests

from denguewatch.config import SELANGOR_PDF_DIR
from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.ingest.download_reports import (
    PAUSE_BETWEEN_REQUESTS_SECONDS,
    PermanentDownloadError,
    fetch_pdf,
    save_atomically,
)
from denguewatch.ingest.parse_all_reports import REPORTS_PARQUET
from denguewatch.ingest.parse_report import parse_report
from denguewatch.ingest.report_manifest import SITE_BASE_URL, local_name_for

WEEKS_TO_LOOK_AHEAD = 3


def weeks_to_look_for(reports, today):
    latest_week = max(zip(reports["report_year"], reports["report_week"]))
    week_start = epi_week_start(*latest_week)
    weeks = []
    for step in range(WEEKS_TO_LOOK_AHEAD):
        week_start += timedelta(weeks=1)
        if week_start + timedelta(days=7) <= today:
            weeks.append(epi_week_of(week_start))
    return weeks


def possible_paths(year, week):
    short_year = year % 100
    paths = []
    for folder in ["denggi", "Denggi"]:
        for file_name in [f"ME{week}_{short_year:02d}.pdf", f"ME{week}_{year}.pdf"]:
            paths.append(f"/images/{year}/{folder}/{file_name}")
    return paths


def download_report(session, year, week):
    for path in possible_paths(year, week):
        try:
            content = fetch_pdf(session, SITE_BASE_URL + path)
        except PermanentDownloadError:
            time.sleep(PAUSE_BETWEEN_REQUESTS_SECONDS)
            continue
        pdf_path = SELANGOR_PDF_DIR / local_name_for(path, year)
        save_atomically(content, pdf_path)
        return pdf_path
    return None


def main():
    reports = pd.read_parquet(REPORTS_PARQUET)
    SELANGOR_PDF_DIR.mkdir(parents=True, exist_ok=True)
    new_reports = []
    with requests.Session() as session:
        for year, week in weeks_to_look_for(reports, date.today()):
            pdf_path = download_report(session, year, week)
            if pdf_path is None:
                print(f"week {week} of {year}: not published yet")
                continue
            new_reports.append(parse_report(pdf_path))
            print(f"week {week} of {year}: downloaded and read {pdf_path.name}")

    if new_reports:
        reports = pd.concat([reports] + new_reports, ignore_index=True)
        reports.to_parquet(REPORTS_PARQUET, index=False)
    print(len(new_reports), "new reports")


if __name__ == "__main__":
    main()
