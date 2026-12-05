from datetime import timedelta

import pandas as pd

from denguewatch.config import INTERIM_DIR, PROCESSED_DIR, SELANGOR_DISTRICTS
from denguewatch.ingest.parse_report import epi_week_start, weeks_in_year

REPORTS = INTERIM_DIR / "reports_table1.parquet"
WEEKLY = PROCESSED_DIR / "weekly_cases.parquet"
GAP_TOTALS = PROCESSED_DIR / "gap_totals.csv"

SOURCE_PRIORITY = ["direct", "prev_week", "cumulative_diff"]
KEY = ["district", "epi_year", "epi_week"]
_NUMBERS = ["cases_this_week", "cases_prev_week", "cum_this_year", "cum_last_year"]


class BuildError(Exception):
    pass


def drop_duplicate_reports(reports):
    key = ["report_year", "report_week", "district"]
    reports = reports.sort_values(["file"])
    distinct = reports.drop_duplicates(subset=key + _NUMBERS)
    clash = distinct[distinct.duplicated(subset=key, keep=False)]
    if not clash.empty:
        raise BuildError(f"files disagree on the same week:\n{clash[key + _NUMBERS + ['file']]}")
    return distinct.drop_duplicates(subset=key).reset_index(drop=True)


def candidates_direct(r):
    out = r.rename(columns={"report_year": "epi_year", "report_week": "epi_week",
                            "cases_this_week": "cases"})
    return out[KEY + ["cases"]].assign(source="direct")


def candidates_prev_week(r):
    out = r.rename(columns={"prev_year": "epi_year", "prev_week": "epi_week",
                            "cases_prev_week": "cases"})
    return out[KEY + ["cases"]].assign(source="prev_week")


def cumulative_last_year(r):
    year = r["report_year"] - 1
    week = [min(w, weeks_in_year(y)) for y, w in zip(year, r["report_week"])]
    out = pd.DataFrame({"district": r["district"], "epi_year": year,
                        "epi_week": week, "cum": r["cum_last_year"]})
    return out.drop_duplicates(subset=KEY).reset_index(drop=True)


def candidates_cumulative_diff(r):
    cum = cumulative_last_year(r)
    before = cum.assign(epi_week=cum["epi_week"] + 1).rename(columns={"cum": "cum_before"})
    m = cum.merge(before, on=KEY, how="left")
    m.loc[m["epi_week"] == 1, "cum_before"] = 0
    m = m.dropna(subset=["cum_before"])
    m["cases"] = (m["cum"] - m["cum_before"]).astype(int)
    m = m[m["cases"] >= 0]
    return m[KEY + ["cases"]].assign(source="cumulative_diff")


def choose_best(candidates):
    rank = candidates["source"].map({s: i for i, s in enumerate(SOURCE_PRIORITY)})
    best = candidates.assign(_rank=rank).sort_values(KEY + ["_rank"])
    return best.drop_duplicates(subset=KEY).drop(columns="_rank")


def epi_weeks_between(first, last):
    weeks, (y, w) = [], first
    while (y, w) <= last:
        weeks.append((y, w))
        y, w = (y + 1, 1) if w == weeks_in_year(y) else (y, w + 1)
    return weeks


def full_grid(first, last):
    weeks = pd.DataFrame(epi_weeks_between(first, last), columns=["epi_year", "epi_week"])
    districts = pd.DataFrame({"district": SELANGOR_DISTRICTS})
    return districts.merge(weeks, how="cross")[KEY]


def build_weekly(reports, first=(2021, 1)):
    r = drop_duplicate_reports(reports)
    candidates = pd.concat([candidates_direct(r), candidates_prev_week(r),
                            candidates_cumulative_diff(r)], ignore_index=True)
    best = choose_best(candidates)

    last = max(zip(r["report_year"], r["report_week"]))
    weekly = full_grid(first, last).merge(best, on=KEY, how="left")
    weekly["cases"] = weekly["cases"].astype("Int64")
    weekly["week_start"] = [epi_week_start(y, w) for y, w in zip(weekly.epi_year, weekly.epi_week)]
    weekly["week_end"] = [d + timedelta(days=6) for d in weekly["week_start"]]
    return weekly[["district", "epi_year", "epi_week", "week_start", "week_end", "cases", "source"]]


def revision_check(reports, other):
    r = drop_duplicate_reports(reports)
    makers = {"prev_week": candidates_prev_week, "cumulative_diff": candidates_cumulative_diff}
    both = candidates_direct(r).merge(makers[other](r), on=KEY, suffixes=("_first", "_later"))
    diff = both["cases_later"] - both["cases_first"]
    return {"pairs": len(both), "identical_%": round(float(100 * (diff == 0).mean()), 1),
            "mean_diff": round(float(diff.mean()), 2), "max_abs_diff": int(diff.abs().max())}


def gap_totals(reports, weekly):
    r = drop_duplicate_reports(reports)
    this_year = pd.concat([
        r.assign(epi_week=r.report_week, cum=r.cum_this_year),
        r.assign(epi_week=r.report_week - 1, cum=r.cum_this_year - r.cases_this_week),
        r.assign(epi_week=r.report_week - 2,
                 cum=r.cum_this_year - r.cases_this_week - r.cases_prev_week),
    ]).rename(columns={"report_year": "epi_year"})
    cum = pd.concat([cumulative_last_year(r), this_year[KEY + ["cum"]]])
    cum = cum[cum["epi_week"] >= 1].drop_duplicates(subset=KEY)
    cum_at = cum.set_index(KEY)["cum"].to_dict()

    rows = []
    missing = weekly[weekly["cases"].isna()]
    for (district, year), g in missing.groupby(["district", "epi_year"]):
        weeks = sorted(g["epi_week"])
        runs, start = [], weeks[0]
        for a, b in zip(weeks, weeks[1:] + [None]):
            if b != a + 1:
                runs.append((start, a))
                start = b
        for a, b in runs:
            before = 0 if a == 1 else cum_at.get((district, year, a - 1))
            end = cum_at.get((district, year, b))
            rows.append({"district": district, "epi_year": year, "first_week": a,
                         "last_week": b, "n_weeks": b - a + 1,
                         "total_cases": None if before is None or end is None else int(end - before)})
    return pd.DataFrame(rows)


def main():
    reports = pd.read_parquet(REPORTS)
    weekly = build_weekly(reports)
    gaps = gap_totals(reports, weekly)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    weekly.to_parquet(WEEKLY, index=False)
    gaps.to_csv(GAP_TOTALS, index=False)

    n_weeks = weekly.groupby(["epi_year", "epi_week"]).ngroups
    print(f"{len(weekly)} rows = {n_weeks} weeks x {weekly['district'].nunique()} districts -> {WEEKLY.name}")
    print("\nRows per source:")
    print(weekly["source"].value_counts(dropna=False).to_string())
    print("\nMissing weeks per year (per district):")
    print((weekly[weekly["cases"].isna()].groupby("epi_year")["epi_week"].nunique()
           .reindex(sorted(weekly.epi_year.unique()), fill_value=0)).to_string())
    print("\nRevision check (first published count vs later count):")
    for other in ["prev_week", "cumulative_diff"]:
        print(f"  vs {other:16s}", revision_check(reports, other))
    negative = weekly[weekly["cases"] < 0]
    if not negative.empty:
        print("\nWARNING: negative weekly counts:\n", negative.to_string(index=False))
    known = gaps["total_cases"].notna().sum() if not gaps.empty else 0
    print(f"\n{len(gaps)} gap runs (all districts), total known for {known} -> {GAP_TOTALS.name}")


if __name__ == "__main__":
    main()
