import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

from denguewatch.config import OUTPUTS_DIR

TEXT_FILE = Path(__file__).parent / "report_text.csv"
LANGUAGES = {"en": "english", "ms": "malay"}
SITES_IN_REPORT = 10


def report_texts(language):
    table = pd.read_csv(TEXT_FILE)
    return dict(zip(table["key"], table[LANGUAGES[language]]))


def reasons_sentence(reasons, sentences):
    parts = []
    for reason in reasons.itertuples():
        name = sentences[reason.feature]
        if reason.effect_pct >= 0:
            parts.append(sentences["reason_up"].format(reason=name, percent=f"{reason.effect_pct:.1f}"))
        else:
            parts.append(sentences["reason_down"].format(reason=name, percent=f"{-reason.effect_pct:.1f}"))
    return "; ".join(parts)


def weekly_report(folder, language):
    sentences = report_texts(language)
    risk_words = {"normal": sentences["risk_normal"], "high": sentences["risk_high"],
                  "very high": sentences["risk_very_high"]}
    summary = json.loads((folder / "summary.json").read_text())
    forecasts = pd.read_csv(folder / "forecasts.csv")
    reasons = pd.read_csv(folder / "reasons.csv")
    sites = gpd.read_file(folder / "sites.geojson").sort_values("rank").head(SITES_IN_REPORT)
    two_weeks_ahead = forecasts[forecasts["weeks_ahead"] == 2].iloc[0]
    four_weeks_ahead = forecasts[forecasts["weeks_ahead"] == 4].iloc[0]

    lines = [f"# {sentences['title']}", ""]
    lines.append(sentences["data_up_to"].format(week=summary["latest_data_week"], year=summary["latest_data_year"],
                                                start=summary["latest_data_week_start"]))
    lines.append(sentences["forecast_for"].format(
        near_week=two_weeks_ahead["target_week"], near_year=two_weeks_ahead["target_year"],
        far_week=four_weeks_ahead["target_week"], far_year=four_weeks_ahead["target_year"]))

    lines += ["", f"## {sentences['watch_heading']}", ""]
    to_watch = forecasts[forecasts["risk_level"] != "normal"].sort_values(["weeks_ahead", "district"])
    if to_watch.empty:
        lines.append(sentences["no_district"])
    for forecast in to_watch.itertuples():
        watch_line = sentences["watch_line"].format(
            district=forecast.district, risk=risk_words[forecast.risk_level], weeks=forecast.weeks_ahead,
            cases=f"{forecast.forecast_cases:.0f}", high_from=f"{forecast.high_from:.0f}")
        matching_reasons = reasons[(reasons["district"] == forecast.district)
                                   & (reasons["weeks_ahead"] == forecast.weeks_ahead)].head(3)
        lines.append("- " + watch_line)
        lines.append("  " + sentences["main_reasons"].format(reasons=reasons_sentence(matching_reasons, sentences)))

    lines += ["", f"## {sentences['all_heading']}", ""]
    in_two_weeks = sentences["column_in_weeks"].format(weeks=2)
    in_four_weeks = sentences["column_in_weeks"].format(weeks=4)
    lines.append(f"| {sentences['column_district']} | {in_two_weeks} | {in_four_weeks} |")
    lines.append("|---|---|---|")
    for district, district_forecasts in forecasts.groupby("district"):
        cells = []
        for weeks_ahead in [2, 4]:
            forecast = district_forecasts[district_forecasts["weeks_ahead"] == weeks_ahead].iloc[0]
            cells.append(f"{forecast['forecast_cases']:.0f} ({risk_words[forecast['risk_level']]})")
        lines.append(f"| {district} | {cells[0]} | {cells[1]} |")

    lines += ["", f"## {sentences['sites_heading']}", "", sentences["sites_intro"].format(count=len(sites)), ""]
    for site in sites.itertuples():
        lines.append(sentences["site_line"].format(
            rank=site.rank, site_id=site.site_id, district=site.district, area=f"{site.area_ha:.1f}",
            people=f"{site.population_within_1km:,.0f}", bare=f"{site.bare_share_pct:.0f}",
            link=f"https://www.google.com/maps?q={site.latitude},{site.longitude}"))

    lines += ["", f"## {sentences['about_heading']}", "", sentences["about_forecast"], "",
              sentences["about_reasons"], "", sentences["sources"]]
    return "\n".join(lines) + "\n"


def write_reports(folder):
    for language in LANGUAGES:
        (folder / f"report_{language}.md").write_text(weekly_report(folder, language))


if __name__ == "__main__":
    folder = sorted(OUTPUTS_DIR.glob("*_W*"))[-1]
    write_reports(folder)
    print("reports saved to", folder)
