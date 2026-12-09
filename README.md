# DengueWatch

**Early-warning system for dengue in Selangor, Malaysia, using fresh-construction signals from Sentinel-2 satellite imagery.**

Existing tools (iDengue, outbreak.my) show where dengue *has been*. DengueWatch forecasts where it *will be* 2–4 weeks ahead, per district, and ranks construction sites for health-team inspection.

> 🚧 Work in progress. Current step: monitoring, retraining and deployment (MLOps).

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
  geo/              district boundaries
  sites/            construction sites from satellite data, ranking and checks
  weekly_update.py  weekly forecasts, risk levels, reasons and site list
  weekly_report.py  weekly report in English and Malay
  report_text.csv   every sentence of the report, in English and Malay side by side
  api.py            FastAPI service that serves the saved weekly results
  app.py            Streamlit web app, reads everything from the API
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

Construction sites for one four-week period (Earth Engine), ranked for inspection, then compared with the outbreak localities listed on iDengue that day:

```bash
python -m denguewatch.sites.find_sites                    # latest period -> data/processed/construction_sites/
python -m denguewatch.sites.rank_sites 2026 47            # -> reports/results/site_priority_2026_W47.csv
python -m denguewatch.ingest.collect_idengue_outbreaks    # today's lists -> data/processed/idengue_outbreaks/ (about 15 minutes the first time)
python -m denguewatch.sites.check_against_outbreaks 2026 47 2026-12-07
```

Every week, after new case data arrives, one command saves the forecasts (2 and 4 weeks ahead), risk levels, the reasons behind each forecast, the ranked sites and a short report in English and Malay to `data/outputs/<year>_W<week>/`:

```bash
python -m denguewatch.weekly_update
```

The API serves those saved results (latest week unless `week=2026_W47` is given). Start it and open http://localhost:8000/docs to try every endpoint:

```bash
uvicorn denguewatch.api:app --reload
```

| Endpoint | What it returns |
|---|---|
| `/weeks` | weeks that have results |
| `/districts` | district shapes as GeoJSON, for the map |
| `/summary` | which data week the results are based on |
| `/forecasts?weeks_ahead=2` | forecast, usual range and risk level for each district |
| `/reasons?district=Gombak&limit=5` | the strongest reasons behind each forecast |
| `/sites?district=Gombak&limit=50` | ranked construction sites as GeoJSON |
| `/report?language=ms` | the weekly report in English (`en`) or Malay (`ms`) |

With the API running, start the web app in a second terminal. It shows a map of each district's risk level with the top construction sites, the reasons behind each district's forecast, and a downloadable inspection list:

```bash
streamlit run src/denguewatch/app.py
```

The app finds the API at `http://localhost:8000`; set `DENGUEWATCH_API_URL` if it runs somewhere else.

## Setup

```bash
conda env create -f environment.yml
conda activate denguewatch
pytest
```

The same tests run on GitHub Actions on every push to `main` and on every pull request (`.github/workflows/tests.yml`). They use small made-up data, so they don't need the downloaded data or an Earth Engine account.

## Roadmap

1. Weekly dengue dataset for Selangor's 9 districts (from JKN Selangor PDFs)
2. Weather and district boundaries
3. EDA and baseline model
4. Construction detection from Sentinel-2
5. Forecast model with construction signal vs. baseline
6. Construction-site risk score
7. Web app, API, weekly report in English and Malay
8. MLOps: monitoring, retraining, CI/CD, deployment
