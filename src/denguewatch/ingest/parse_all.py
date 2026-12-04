import pandas as pd

from denguewatch.config import INTERIM_DIR, SELANGOR_PDF_DIR
from denguewatch.ingest.parse_report import parse_report

OUTPUT = INTERIM_DIR / "reports_table1.parquet"
ERRORS = INTERIM_DIR / "parse_errors.csv"


def parse_all():
    frames, errors = [], []
    pdfs = sorted(SELANGOR_PDF_DIR.glob("*.pdf"))
    for path in pdfs:
        try:
            frames.append(parse_report(path))
        except Exception as err:
            errors.append({"file": path.name, "error_type": type(err).__name__, "error": str(err)})

    reports = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return reports, pd.DataFrame(errors, columns=["file", "error_type", "error"])


def main():
    reports, errors = parse_all()
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    reports.to_parquet(OUTPUT, index=False)
    errors.to_csv(ERRORS, index=False)

    n_files = reports["file"].nunique() if not reports.empty else 0
    print(f"Parsed {n_files} reports ({len(reports)} rows) -> {OUTPUT.name}")
    print(f"Failed: {len(errors)} -> {ERRORS.name}")
    if not errors.empty:
        print(errors.to_string(index=False))

    if not reports.empty:
        per_week = reports.groupby(["report_year", "report_week"])["file"].nunique()
        dupes = per_week[per_week > 1]
        if not dupes.empty:
            print("\nWeeks covered by more than one file:\n", dupes.to_string())


if __name__ == "__main__":
    main()
