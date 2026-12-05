import pandas as pd

from denguewatch.config import INTERIM_DIR, SELANGOR_PDF_DIR
from denguewatch.ingest.parse_report import parse_report

REPORTS_PARQUET = INTERIM_DIR / "report_district_counts.parquet"
PARSE_ERRORS_CSV = INTERIM_DIR / "parse_errors.csv"


def parse_all_reports():
    parsed, errors = [], []
    for pdf_path in sorted(SELANGOR_PDF_DIR.glob("*.pdf")):
        try:
            parsed.append(parse_report(pdf_path))
        except Exception as error:
            errors.append({"source_file": pdf_path.name, "error_type": type(error).__name__,
                           "error": str(error)})
    reports = pd.concat(parsed, ignore_index=True) if parsed else pd.DataFrame()
    return reports, pd.DataFrame(errors, columns=["source_file", "error_type", "error"])


def main():
    reports, errors = parse_all_reports()
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    reports.to_parquet(REPORTS_PARQUET, index=False)
    errors.to_csv(PARSE_ERRORS_CSV, index=False)

    report_count = reports["source_file"].nunique() if not reports.empty else 0
    print(f"Parsed {report_count} reports ({len(reports)} rows) -> {REPORTS_PARQUET.name}")
    print(f"Failed: {len(errors)} -> {PARSE_ERRORS_CSV.name}")
    if not errors.empty:
        print(errors.to_string(index=False))

    if not reports.empty:
        files_per_week = reports.groupby(["report_year", "report_week"])["source_file"].nunique()
        duplicated_weeks = files_per_week[files_per_week > 1]
        if not duplicated_weeks.empty:
            print("\nWeeks covered by more than one file:\n", duplicated_weeks.to_string())


if __name__ == "__main__":
    main()
