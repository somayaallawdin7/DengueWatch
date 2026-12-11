import json

import geopandas as gpd
import pandas as pd
from fastapi import FastAPI, HTTPException

from denguewatch.config import OUTPUTS_DIR, SITES_DIR
from denguewatch.geo.boundaries import DISTRICTS_GEOJSON

app = FastAPI(title="DengueWatch API")


def available_weeks():
    return sorted(folder.name for folder in OUTPUTS_DIR.glob("*_W*") if (folder / "summary.json").exists())


def week_folder(week):
    weeks = available_weeks()
    if not weeks:
        raise HTTPException(404, "no weekly results yet, run python -m denguewatch.weekly_update")
    if week is None:
        week = weeks[-1]
    if week not in weeks:
        raise HTTPException(404, f"no results for {week}, available: {weeks}")
    return OUTPUTS_DIR / week


def as_records(table):
    return json.loads(table.to_json(orient="records"))


@app.get("/weeks")
def weeks():
    return available_weeks()


@app.get("/districts")
def districts():
    return json.loads(DISTRICTS_GEOJSON.read_text())


@app.get("/summary")
def summary(week: str = None):
    folder = week_folder(week)
    result = json.loads((folder / "summary.json").read_text())
    result["week"] = folder.name
    return result


@app.get("/forecasts")
def forecasts(week: str = None, weeks_ahead: int = None):
    table = pd.read_csv(week_folder(week) / "forecasts.csv")
    if weeks_ahead is not None:
        table = table[table["weeks_ahead"] == weeks_ahead]
    return as_records(table)


@app.get("/reasons")
def reasons(week: str = None, district: str = None, weeks_ahead: int = None, limit: int = 5):
    table = pd.read_csv(week_folder(week) / "reasons.csv")
    if district is not None:
        table = table[table["district"] == district]
    if weeks_ahead is not None:
        table = table[table["weeks_ahead"] == weeks_ahead]
    table = table.groupby(["district", "weeks_ahead"]).head(limit)
    return as_records(table.drop(columns="log_effect"))


@app.get("/sites")
def sites(week: str = None, district: str = None, limit: int = 50):
    folder = week_folder(week)
    sites_period = json.loads((folder / "summary.json").read_text())["sites_period"]
    shapes = gpd.read_file(SITES_DIR / f"{sites_period}.geojson")[["site_id", "geometry"]]
    table = shapes.merge(pd.read_csv(folder / "site_scores.csv"), on="site_id")
    if district is not None:
        table = table[table["district"] == district]
    table = table.sort_values("rank").head(limit)
    return json.loads(table.to_json())


@app.get("/report")
def report(week: str = None, language: str = "en"):
    if language not in ("en", "ms"):
        raise HTTPException(404, "language must be en (English) or ms (Malay)")
    folder = week_folder(week)
    report_file = folder / f"report_{language}.md"
    if not report_file.exists():
        raise HTTPException(404, f"no report for {folder.name}, run python -m denguewatch.weekly_report")
    return {"week": folder.name, "language": language, "text": report_file.read_text()}
