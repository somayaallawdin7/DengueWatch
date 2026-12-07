from datetime import timedelta

import pandas as pd

from denguewatch.config import INTERIM_DIR, PROCESSED_DIR, SELANGOR_DISTRICTS
from denguewatch.epiweek import epi_week_start, weeks_in_year

REPORTS_PARQUET = INTERIM_DIR / "report_district_counts.parquet"
WEEKLY_CASES_PARQUET = PROCESSED_DIR / "weekly_cases.parquet"
MISSING_WEEK_TOTALS_CSV = PROCESSED_DIR / "missing_week_totals.csv"

COUNT_SOURCE_PRIORITY = ["direct", "previous_week", "cumulative_difference"]
WEEK_KEY = ["district", "epi_year", "epi_week"]
COUNT_COLUMNS = ["cases_this_week", "cases_previous_week", "cumulative_this_year", "cumulative_last_year"]


class ConflictingReportsError(Exception):
    pass


def drop_duplicate_reports(reports):
    report_key = ["report_year", "report_week", "district"]
    reports = reports.sort_values("source_file")
    distinct = reports.drop_duplicates(subset=report_key + COUNT_COLUMNS)
    conflicts = distinct[distinct.duplicated(subset=report_key, keep=False)]
    if not conflicts.empty:
        raise ConflictingReportsError(
            f"files disagree on the same week:\n{conflicts[report_key + COUNT_COLUMNS + ['source_file']]}")
    return distinct.drop_duplicates(subset=report_key).reset_index(drop=True)


def direct_counts(reports):
    counts = reports.rename(columns={"report_year": "epi_year", "report_week": "epi_week",
                                     "cases_this_week": "cases"})
    return counts[WEEK_KEY + ["cases"]].assign(count_source="direct")


def previous_week_counts(reports):
    counts = reports.rename(columns={"previous_week_year": "epi_year", "previous_week": "epi_week",
                                     "cases_previous_week": "cases"})
    return counts[WEEK_KEY + ["cases"]].assign(count_source="previous_week")


def last_year_cumulatives(reports):
    last_year = reports["report_year"] - 1
    week = [min(report_week, weeks_in_year(year)) for year, report_week in zip(last_year, reports["report_week"])]
    cumulatives = pd.DataFrame({"district": reports["district"], "epi_year": last_year,
                                "epi_week": week, "cumulative": reports["cumulative_last_year"]})
    return cumulatives.drop_duplicates(subset=WEEK_KEY).reset_index(drop=True)


def cumulative_difference_counts(reports):
    cumulatives = last_year_cumulatives(reports)
    week_before = (cumulatives.assign(epi_week=cumulatives["epi_week"] + 1)
                   .rename(columns={"cumulative": "cumulative_week_before"}))
    counts = cumulatives.merge(week_before, on=WEEK_KEY, how="left")
    counts.loc[counts["epi_week"] == 1, "cumulative_week_before"] = 0
    counts = counts.dropna(subset=["cumulative_week_before"])
    counts["cases"] = (counts["cumulative"] - counts["cumulative_week_before"]).astype(int)
    counts = counts[counts["cases"] >= 0]
    return counts[WEEK_KEY + ["cases"]].assign(count_source="cumulative_difference")


def pick_best_source(candidates):
    priority = {source: position for position, source in enumerate(COUNT_SOURCE_PRIORITY)}
    return (candidates.assign(source_rank=candidates["count_source"].map(priority))
            .sort_values(WEEK_KEY + ["source_rank"])
            .drop_duplicates(subset=WEEK_KEY)
            .drop(columns="source_rank"))


def epi_weeks_between(first, last):
    weeks, (year, week) = [], first
    while (year, week) <= last:
        weeks.append((year, week))
        year, week = (year + 1, 1) if week == weeks_in_year(year) else (year, week + 1)
    return weeks


def all_district_weeks(first, last):
    weeks = pd.DataFrame(epi_weeks_between(first, last), columns=["epi_year", "epi_week"])
    districts = pd.DataFrame({"district": SELANGOR_DISTRICTS})
    return districts.merge(weeks, how="cross")[WEEK_KEY]


def build_weekly_cases(reports, first_week=(2021, 1)):
    reports = drop_duplicate_reports(reports)
    candidates = pd.concat([direct_counts(reports), previous_week_counts(reports),
                            cumulative_difference_counts(reports)], ignore_index=True)
    last_week = max(zip(reports["report_year"], reports["report_week"]))

    weekly = all_district_weeks(first_week, last_week).merge(pick_best_source(candidates),
                                                             on=WEEK_KEY, how="left")
    weekly["cases"] = weekly["cases"].astype("Int64")
    weekly["week_start"] = [epi_week_start(year, week) for year, week in zip(weekly["epi_year"], weekly["epi_week"])]
    weekly["week_end"] = [start + timedelta(days=6) for start in weekly["week_start"]]
    return weekly[["district", "epi_year", "epi_week", "week_start", "week_end", "cases", "count_source"]]


def revision_summary(reports, later_source):
    reports = drop_duplicate_reports(reports)
    later_counts = {"previous_week": previous_week_counts, "cumulative_difference": cumulative_difference_counts}[later_source]
    pairs = direct_counts(reports).merge(later_counts(reports), on=WEEK_KEY, suffixes=("_first", "_later"))
    difference = pairs["cases_later"] - pairs["cases_first"]
    return {
        "pairs": len(pairs),
        "identical_pct": round(float((difference == 0).mean() * 100), 1),
        "mean_difference": round(float(difference.mean()), 2),
        "max_abs_difference": int(difference.abs().max()),
    }


def cumulative_lookup(reports):
    this_year = pd.concat([
        reports.assign(epi_week=reports["report_week"],
                       cumulative=reports["cumulative_this_year"]),
        reports.assign(epi_week=reports["report_week"] - 1,
                       cumulative=reports["cumulative_this_year"] - reports["cases_this_week"]),
        reports.assign(epi_week=reports["report_week"] - 2,
                       cumulative=reports["cumulative_this_year"] - reports["cases_this_week"]
                       - reports["cases_previous_week"]),
    ]).rename(columns={"report_year": "epi_year"})

    cumulatives = pd.concat([last_year_cumulatives(reports), this_year[WEEK_KEY + ["cumulative"]]])
    cumulatives = cumulatives[cumulatives["epi_week"] >= 1].drop_duplicates(subset=WEEK_KEY)
    return cumulatives.set_index(WEEK_KEY)["cumulative"].to_dict()


def consecutive_runs(weeks):
    runs = []
    for week in sorted(weeks):
        if runs and week == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], week)
        else:
            runs.append((week, week))
    return runs


def missing_week_totals(reports, weekly):
    cumulative_at = cumulative_lookup(drop_duplicate_reports(reports))
    missing = weekly[weekly["cases"].isna()]
    rows = []
    for (district, year), group in missing.groupby(["district", "epi_year"]):
        for first, last in consecutive_runs(group["epi_week"].tolist()):
            before = 0 if first == 1 else cumulative_at.get((district, year, first - 1))
            at_end = cumulative_at.get((district, year, last))
            total = None if before is None or at_end is None else int(at_end - before)
            rows.append({"district": district, "epi_year": year, "first_week": first,
                         "last_week": last, "weeks": last - first + 1, "total_cases": total})
    return pd.DataFrame(rows)


def main():
    reports = pd.read_parquet(REPORTS_PARQUET)
    weekly = build_weekly_cases(reports)
    gaps = missing_week_totals(reports, weekly)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    weekly.to_parquet(WEEKLY_CASES_PARQUET, index=False)
    gaps.to_csv(MISSING_WEEK_TOTALS_CSV, index=False)

    week_count = weekly.groupby(["epi_year", "epi_week"]).ngroups
    print(f"{len(weekly)} rows = {week_count} weeks x {weekly['district'].nunique()} districts "
          f"-> {WEEKLY_CASES_PARQUET.name}")
    print("\nRows per count source:")
    print(weekly["count_source"].value_counts(dropna=False).to_string())

    missing_weeks = weekly[weekly["cases"].isna()].groupby("epi_year")["epi_week"].nunique()
    print("\nMissing weeks per year:")
    print(missing_weeks.reindex(sorted(weekly["epi_year"].unique()), fill_value=0).to_string())

    print("\nFirst published count vs later count:")
    for later_source in ["previous_week", "cumulative_difference"]:
        print(f"  vs {later_source:16s}", revision_summary(reports, later_source))

    known_totals = int(gaps["total_cases"].notna().sum()) if not gaps.empty else 0
    print(f"\n{len(gaps)} gaps (all districts), total known for {known_totals} -> {MISSING_WEEK_TOTALS_CSV.name}")


if __name__ == "__main__":
    main()
