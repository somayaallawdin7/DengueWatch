# DengueWatch

DengueWatch forecasts weekly dengue cases in the 9 districts of Selangor, Malaysia, 2 and 4 weeks ahead, and uses satellite images to rank new construction sites for mosquito inspection. It updates itself every week from the state health department's reports.

**Try it:** [web app](https://denguewatch-selangor7.streamlit.app) · [API docs](https://denguewatch-api-eyr2.onrender.com/docs) (both run on free plans, so the first visit after a quiet spell can take about a minute)

![The DengueWatch web app](reports/figures/app.png)

## Why I built this

Selangor has more dengue than any other state in Malaysia. The tools that exist today, like the Ministry of Health's iDengue, show where outbreaks are happening right now. By the time a place shows up there, people are already sick.

The *Aedes* mosquito breeds in small pools of clean standing water, and construction sites are full of them: puddles in bare ground, open tanks, foundations filling up with rain. Selangor is building fast. So I wanted to answer two questions a district health team could act on:

1. Which districts are heading for a bad few weeks?
2. Inside those districts, which construction sites should inspectors visit first?

## How it works

1. **Cases.** Every week, JKN Selangor (the state health department) publishes a PDF with the number of cases in each district. I read 213 of these reports, from 2021 to now, into one table of weekly cases per district.
2. **Weather.** Daily rainfall, temperature and humidity for each district come from Open-Meteo.
3. **Construction.** Using Google Earth Engine, I compare satellite land-cover maps (Dynamic World, built from Sentinel-2 images) with the same months a year earlier. Land that was green and is now bare ground or buildings counts as newly cleared. Connected patches of at least one hectare become construction sites.
4. **Forecast.** A LightGBM model, retrained every week, forecasts each district 2 and 4 weeks ahead. Each forecast comes with a risk level and the main reasons behind it, for example "rain in the last 4 weeks pushed this up by 5%".
5. **Sites.** Every construction site gets a score from 0 to 100, based on how many people live within 1 km, how much bare earth is left, signs of standing water, its size and its district's forecast.
6. **Every week, by itself.** GitHub Actions checks for a new report twice a week. When one comes out, it runs everything above, writes a short report in English and Malay, checks the sites against that day's iDengue outbreaks, and saves the results to this repository. The API and the web app redeploy on their own, so no laptop needs to be on.

## Results

All modelling choices were made on a validation period, mid-2023 to the end of 2024. The main measure is the typical percentage error: if it is 27%, a forecast is usually within about 27% of the real count. Every model is compared with simple rules on exactly the same weeks.

| Forecast | Same as the latest week | Average of the last 4 weeks | LightGBM |
|---|---|---|---|
| 2 weeks ahead | 29.3% | 26.8% | **26.7%** |
| 4 weeks ahead | 32.7% | **31.2%** | 32.2% |

To be honest about what this table says: the model beats "same as the latest week", but only matches the four-week average. Dengue counts are very sticky from week to week, which makes simple rules hard to beat. Where the model helps most is in the bigger, busier districts. At 2 weeks ahead, its error in Klang is 13.1% against 16.6% for the latest-week rule, and in Petaling 13.7% against 14.7%. It does worse than the simple rule in Hulu Langat (25.3% against 19.4%) and Gombak.

The satellite signal surprised me. Newly cleared land behaves the way you'd expect: it is highest in fast-growing Petaling, Klang and Sepang, and lowest in rural Sabak Bernam. But adding it to the district forecast barely changes the error (26.8% to 26.7%). At district level, it mostly tells the model how fast a district is growing, which it already partly knew. Its real use is pointing inspectors at specific sites, not improving district totals.

I checked the site ranking against one day of outbreak locations from iDengue. Sites with a higher score were clearly closer to outbreaks (Spearman correlation 0.52, and 24% of the top 50 sites had an outbreak within 1 km, against 13% of the rest). But ranking by population alone did better (0.69), which makes sense, because outbreaks are recorded where people live. I didn't change the weights to fit that one day. The real test is whether new outbreaks in the coming weeks appear near bare, wet sites more than population alone would predict. That needs many more days of outbreak data than one, so the weekly run now checks every new site list against that day's iDengue outbreaks and saves only the distances, not the lists. A second day, a week later, gave nearly the same picture (0.55 against 0.67).

The test period, 2025 to late 2026, is kept untouched. I'll score it once at the end, so the final number is an honest one.

## Decisions I made, and why

**Only Selangor.** It is the only state that publishes weekly cases per district, and together with Kuala Lumpur and Putrajaya it has about two thirds of Malaysia's cases. A national model would need data that isn't published.

**No made-up numbers in the case table.** The health department's site only keeps the current year, so older reports came from the Internet Archive. Using only each week's own report covered 69% of district-weeks. By also reading the "previous week" column of the next report, and the difference between cumulative totals, I got to 91%. The weeks with no source at all stay empty. Filling them in would mix invented numbers with real ones and smooth out the outbreak peaks the model needs to learn from.

**Some archived files lied.** A few "PDFs" were really the website's bot-check page, and fifteen 2022 files were cut off at exactly 1 MB. Now a file is only accepted if it starts and ends like a real PDF; otherwise the next copy is tried. Reports also had typos, like a title copied from the week before, so the week number is read from four places on the page and settled by majority vote.

**Forecasts only see the past.** The data is split by time, never at random. For every week, the model only uses what was known 2 or 4 weeks before. This is slower to evaluate, but it is the only way the error means anything.

**The model predicts the change, not the count.** Tree models can't predict a number bigger than anything they've seen, and 2026 had more dengue than any earlier year. So the model predicts how much the next weeks will differ from the last four weeks' average.

**Risk is relative to each district.** 250 cases is an ordinary week in Petaling but a terrible one in Hulu Selangor. A forecast is "high" when it reaches the district's 25% busiest weeks of the last three years, and "very high" at its 10% busiest.

**The report is built from fixed sentences, not written by an AI model.** A health report shouldn't be able to invent a number. Every sentence lives in one file with English and Malay side by side, and a test checks that both versions use the same numbers.

**Results are made once a week and saved.** The data changes once a week, so there's no reason to rerun the model on every visit. A FastAPI service serves the saved results and the Streamlit app reads only from the API, so everyone sees the same numbers and past forecasts are never rewritten.

**The system watches its own error.** Each week, older forecasts are compared with the counts that have since been reported. If the error over the last 8 weeks goes above 1.5 times the validation error, the weekly run fails and GitHub sends me an email. One bad week shouldn't raise an alarm; two bad months means something has changed.

**Respecting the data sources.** The health department's site blocks scripts on its homepage, so I don't try to get around that. The weekly run only asks for the few public file addresses the reports are published under. iDengue data is used only to check the site ranking, with slow, spaced requests, and the raw lists aren't republished.

## What's next

- Watch 8 weeks of real forecasts, then decide whether to fall back to the simple rule in districts where the model is worse, like Hulu Langat.
- After a few months of weekly outbreak checks, test whether the site score adds anything beyond population.
- Have a native Malay speaker check the Malay report once.
- Score the untouched test period at the end.

## Run it yourself

```bash
conda env create -f environment.yml
conda activate denguewatch
pytest
```

The 92 tests use small made-up data, so they don't need the downloaded data or an Earth Engine account. They also run on GitHub Actions on every push.

To see the app with the saved weekly results, start the API and then the app in a second terminal:

```bash
uvicorn denguewatch.api:app --reload
streamlit run src/denguewatch/app.py
```

The API docs are at http://localhost:8000/docs. The app looks for the API at `http://localhost:8000`; set `DENGUEWATCH_API_URL` if it is somewhere else.

To rebuild everything from scratch, run these from the project root. The satellite steps need a Google Earth Engine account.

```bash
python -m denguewatch.ingest.report_manifest      # list of report PDFs
python -m denguewatch.ingest.download_reports     # download them
python -m denguewatch.ingest.parse_all_reports    # read the numbers out of each PDF
python -m denguewatch.ingest.build_weekly_cases   # one table of weekly cases per district
python -m denguewatch.geo.boundaries              # district shapes and weather points
python -m denguewatch.ingest.build_weekly_weather # weekly weather per district
python -m denguewatch.ingest.build_cleared_land   # newly cleared land (Earth Engine, about 40 minutes)
python -m denguewatch.models.evaluate_baselines   # score the simple rules
python -m denguewatch.models.evaluate_lightgbm    # score the model against them
python -m denguewatch.sites.find_sites            # construction sites (Earth Engine)
python -m denguewatch.weekly_update               # this week's forecasts, sites and reports
```

The weekly run on GitHub signs in to Earth Engine with a service account, whose key is kept in the repository secret `EARTH_ENGINE_KEY`.

| API endpoint | What it returns |
|---|---|
| `/weeks` | weeks that have results |
| `/summary` | which data week the results are based on |
| `/forecasts?weeks_ahead=2` | forecast, usual range and risk level for each district |
| `/reasons?district=Gombak` | the main reasons behind a district's forecast |
| `/sites?district=Gombak&limit=50` | ranked construction sites as GeoJSON |
| `/districts` | district shapes as GeoJSON |
| `/report?language=ms` | the weekly report in English (`en`) or Malay (`ms`) |

## Project structure

```
data/
  raw/          downloaded files (only the small cleared land measurements are kept in Git)
  interim/      numbers read from the report PDFs
  processed/    model-ready tables and construction site shapes
  outputs/      one folder per week of results, plus the forecast errors
src/denguewatch/
  ingest/           downloading and reading reports, weather and satellite data
  geo/              district boundaries
  features/         joining tables and building model inputs
  models/           simple rules, LightGBM and their evaluation
  sites/            finding, ranking and checking construction sites
  weekly_update.py  the weekly forecasts, reasons and site scores
  weekly_report.py  the weekly report in English and Malay
  monitoring.py     compares past forecasts with what really happened
  api.py            FastAPI service
  app.py            Streamlit web app
notebooks/          data exploration
reports/            charts and saved results
tests/              pytest tests
.github/workflows/  tests on every push, and the weekly run
render.yaml         the API's settings on Render
```

## Data sources

- Weekly dengue cases: JKN Selangor weekly reports (jknselangor.moh.gov.my); 2021 to 2025 from copies kept by the Internet Archive
- Weather: Open-Meteo historical weather API (ERA5 and ERA5-Land, CC BY 4.0)
- District boundaries: Malaysia Subnational Administrative Boundaries, UNHCR on HDX (CC BY-IGO)
- Land cover: Google Dynamic World (CC BY 4.0), through Google Earth Engine
- Population: WorldPop (CC BY 4.0)
- Outbreak locations, for checking only: iDengue, Ministry of Health Malaysia
