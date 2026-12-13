import pandas as pd

from denguewatch.sites.check_against_outbreaks import compare_rankings, km_to_nearest_outbreak


def test_each_site_gets_the_distance_to_its_closest_outbreak():
    sites = pd.DataFrame({"latitude": [3.0, 3.0], "longitude": [101.5, 101.6]})
    outbreaks = pd.DataFrame({"latitude": [3.0, 3.0, None], "longitude": [101.51, 101.8, 101.6]})
    distances = km_to_nearest_outbreak(sites, outbreaks)
    assert 1.0 < distances[0] < 1.2
    assert 10 < distances[1] < 11.5


def test_a_score_that_follows_closeness_is_ranked_first():
    sites = pd.DataFrame({
        "risk_score": [90, 80, 20, 10],
        "population_within_1km": [100, 300, 200, 400],
        "area_ha": [1, 2, 3, 4],
        "outbreak_km": [0.5, 1.5, 3.0, 4.0],
    })
    comparison = compare_rankings(sites, top_count=2).set_index("ranking")
    assert comparison.loc["risk_score", "correlation_with_closeness"] == 1.0
    assert comparison.loc["risk_score", "top_2_within_1km_pct"] == 50.0
    assert comparison.loc["risk_score", "others_within_1km_pct"] == 0.0
