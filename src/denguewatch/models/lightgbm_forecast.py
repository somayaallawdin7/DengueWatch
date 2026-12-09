from datetime import timedelta

import lightgbm
import numpy as np
import pandas as pd

from denguewatch.epiweek import epi_week_of, epi_week_start
from denguewatch.features.forecast_features import FEATURE_COLUMNS

MODEL_SETTINGS = {
    "objective": "l1",
    "n_estimators": 150,
    "learning_rate": 0.03,
    "num_leaves": 7,
    "min_child_samples": 50,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "random_state": 0,
    "n_jobs": 1,
    "verbose": -1,
}


def training_rows(table, forecast_week_index):
    target_week_index = table["week_index"] + table["weeks_ahead"]
    known = (target_week_index <= forecast_week_index) & table["target_change"].notna()
    return table[known]


def train_model(rows):
    model = lightgbm.LGBMRegressor(**MODEL_SETTINGS)
    model.fit(rows[FEATURE_COLUMNS], rows["target_change"])
    return model


def forecast_cases(model, rows):
    predicted_change = model.predict(rows[FEATURE_COLUMNS])
    return np.clip(np.expm1(rows["log_average_last_4_weeks"] + predicted_change), 0, None).to_numpy()


def forecast_latest_week(table, year, week):
    rows = table[(table["forecast_year"] == year) & (table["forecast_week"] == week)].copy()
    weeks_ahead = int(rows["weeks_ahead"].iloc[0])
    target_year, target_week = epi_week_of(epi_week_start(year, week) + timedelta(weeks=weeks_ahead))
    rows["target_week_of_year"] = target_week
    model = train_model(training_rows(table, rows["week_index"].max()))
    return model, rows


def feature_contributions(model, rows):
    contributions = model.predict(rows[FEATURE_COLUMNS], pred_contrib=True)
    return pd.DataFrame(contributions[:, :-1], columns=FEATURE_COLUMNS, index=rows.index)


def week_by_week_forecasts(table, forecast_week_indexes):
    forecasts, importances = [], []
    for forecast_week_index in forecast_week_indexes:
        rows = table[(table["week_index"] == forecast_week_index) & table["log_average_last_4_weeks"].notna()]
        if rows.empty:
            continue
        model = train_model(training_rows(table, forecast_week_index))
        forecasts.append(rows[["district", "epi_year", "epi_week", "weeks_ahead"]]
                         .assign(lightgbm=forecast_cases(model, rows)))
        importances.append(pd.Series(model.booster_.feature_importance("gain"), index=FEATURE_COLUMNS))
    forecasts = pd.concat(forecasts, ignore_index=True)
    forecasts["district"] = forecasts["district"].astype(str)
    importance = pd.concat(importances, axis=1).mean(axis=1)
    importance = (importance / importance.sum() * 100).round(1).sort_values(ascending=False)
    return forecasts, importance.to_frame("share_of_gain_pct")
