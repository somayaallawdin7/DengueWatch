# DengueWatch

**Early-warning system for dengue in Selangor, Malaysia, using fresh-construction signals from Sentinel-2 satellite imagery.**

Existing tools (iDengue, outbreak.my) show where dengue *has been*. DengueWatch forecasts where it *will be* 2–4 weeks ahead, per district, and ranks construction sites for health-team inspection.

> 🚧 Work in progress. Current step: first forecasting model (LightGBM).

## Project structure

```
data/
  raw/          downloaded source files (not in Git)
  interim/      extracted, not yet cleaned
  processed/    model-ready datasets
src/denguewatch/
  config.py         paths and constants
  epiweek.py        epidemiological week calendar
  plot_style.py     shared chart style
  ingest/           download and parse dengue reports and weather
  geo/              district boundaries (later: Sentinel-2, WorldPop)
  features/         joining tables, feature engineering
  models/           baseline and forecasting models
notebooks/          EDA and experiments
reports/figures/    charts saved by the notebooks
tests/              pytest tests
```

## Data pipeline

Run in this order from the project root:

```bash
python -m denguewatch.ingest.report_manifest      # list of report PDFs to fetch
python -m denguewatch.ingest.download_reports     # PDFs -> data/raw/selangor_pdfs/
python -m denguewatch.ingest.parse_all_reports    # -> data/interim/report_district_counts.parquet
python -m denguewatch.ingest.build_weekly_cases   # -> data/processed/weekly_cases.parquet
python -m denguewatch.geo.boundaries              # -> district polygons and weather points
python -m denguewatch.ingest.build_weekly_weather # -> data/processed/weekly_weather.parquet
python -m denguewatch.ingest.build_cleared_land   # -> data/processed/cleared_land_by_district.parquet (Earth Engine, about 40 minutes)
```

Then score the baseline forecasts (validation period; results in `reports/results/`):

```bash
python -m denguewatch.models.evaluate_baselines
python -m denguewatch.models.evaluate_lightgbm   # LightGBM vs. baselines, about 10 seconds
```

## Setup

```bash
conda env create -f environment.yml
conda activate denguewatch
pytest
```

## Roadmap

1. Weekly dengue dataset for Selangor's 9 districts (from JKN Selangor PDFs)
2. Weather and district boundaries
3. EDA and baseline model
4. Construction detection from Sentinel-2
5. Forecast model with construction signal vs. baseline
6. Construction-site risk score
7. Web app, API, weekly LLM report
8. MLOps: monitoring, retraining, CI/CD, deployment
