# DengueWatch

**Early-warning system for dengue in Selangor, Malaysia, using fresh-construction signals from Sentinel-2 satellite imagery.**

Existing tools (iDengue, outbreak.my) show where dengue *has been*. DengueWatch forecasts where it *will be* 2–4 weeks ahead, per district, and ranks construction sites for health-team inspection.

> 🚧 Work in progress. Current step: building the weekly district-level dataset.

## Project structure

```
data/
  raw/          downloaded source files (not in Git)
  interim/      extracted, not yet cleaned
  processed/    model-ready datasets
src/denguewatch/
  config.py     paths and constants
  ingest/       download & parse JKN Selangor weekly PDFs
  geo/          district boundaries, Sentinel-2, WorldPop
  features/     feature engineering
  models/       baseline and forecasting models
notebooks/      EDA and experiments
tests/          pytest tests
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
