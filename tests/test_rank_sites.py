import numpy as np
import pandas as pd

from denguewatch.sites.rank_sites import score_sites


def sites(**overrides):
    table = pd.DataFrame({
        "site_id": ["S0001", "S0002", "S0003"],
        "district": ["Gombak", "Klang", "Sepang"],
        "area_ha": [2.0, 10.0, 1.0],
        "bare_share_pct": [10.0, 90.0, 0.0],
        "peak_water_probability_pct": [5.0, 30.0, 1.0],
        "population_within_1km": [500.0, 9000.0, 20.0],
        "district_outlook_ratio": [1.0, 1.4, 0.8],
    })
    return table.assign(**overrides)


def test_site_higher_on_every_measure_ranks_first():
    ranked = score_sites(sites())
    assert ranked["site_id"].tolist() == ["S0002", "S0001", "S0003"]
    assert ranked["rank"].tolist() == [1, 2, 3]


def test_scores_stay_between_0_and_100():
    ranked = score_sites(sites())
    assert ranked["risk_score"].between(0, 100).all()


def test_missing_water_reading_counts_as_middle_value():
    ranked = score_sites(sites(peak_water_probability_pct=[np.nan, np.nan, np.nan])).set_index("site_id")
    expected = 0.5 * 0.15 * 100
    assert ranked["risk_score"].min() >= expected - 0.1


def test_reasons_name_the_strongest_measures_with_their_values():
    ranked = score_sites(sites()).set_index("site_id")
    assert "9,000 people live within 1 km" in ranked.loc["S0002", "reasons"]
    assert "Water" not in ranked.loc["S0002", "reasons"]
