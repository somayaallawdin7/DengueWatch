import numpy as np
import pandas as pd

EVALUATION_PERIODS = {
    "validation": ((2023, 27), (2024, 52)),
    "test": ((2025, 1), (2026, 47)),
}
REFERENCE_MODEL = "same_as_latest_week"


def period_of(epi_year, epi_week):
    for period, (first_week, last_week) in EVALUATION_PERIODS.items():
        if first_week <= (epi_year, epi_week) <= last_week:
            return period
    return "training"


def add_period(forecasts):
    periods = [period_of(year, week) for year, week in zip(forecasts["epi_year"], forecasts["epi_week"])]
    return forecasts.assign(period=periods)


def mean_absolute_log_error(actual, forecast):
    return float(np.mean(np.abs(np.log1p(forecast) - np.log1p(actual))))


def typical_percent_error(actual, forecast):
    return float((np.exp(mean_absolute_log_error(actual, forecast)) - 1) * 100)


def average_error_in_cases(actual, forecast):
    return float(np.mean(np.abs(forecast - actual)))


def rows_with_known_cases(forecasts):
    return forecasts[forecasts["actual_cases"].notna() & forecasts["latest_week_cases"].notna()]


def score_models(forecasts, models):
    rows = []
    for model in models:
        scored = forecasts[forecasts[model].notna()]
        if scored.empty:
            continue
        log_error = mean_absolute_log_error(scored["actual_cases"], scored[model])
        reference_log_error = mean_absolute_log_error(scored["actual_cases"], scored[REFERENCE_MODEL])
        rows.append({
            "model": model,
            "forecast_count": len(scored),
            "typical_percent_error": round(typical_percent_error(scored["actual_cases"], scored[model]), 1),
            "average_error_cases": round(average_error_in_cases(scored["actual_cases"], scored[model]), 1),
            "improvement_over_latest_week_pct": round((1 - log_error / reference_log_error) * 100, 1),
        })
    return pd.DataFrame(rows)
