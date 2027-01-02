import os
import sys

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../app")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engine import HeroValEngine
from main import app


@pytest.fixture(scope="module")
def engine():
    return HeroValEngine()


@pytest.fixture(scope="module")
def api_client():
    return TestClient(app)


def whitefield(**overrides):
    payload = {
        "city": "Bangalore",
        "locality": "Whitefield",
        "carpet_sqft": 1200,
        "bhk": 2,
        "rera_approved": 1,
        "ready_to_move": 1,
        "under_construction": 0,
        "resale": 1,
    }
    payload.update(overrides)
    return payload


def test_01_real_listing_rate_table_loaded(engine):
    assert ("Bangalore", "Whitefield") in engine.locality_rates
    assert int(engine.locality_rates[("Bangalore", "Whitefield")].sample_size) >= 10
    assert "Bangalore" in engine.city_rates


def test_02_whitefield_value_uses_listing_median_not_circular(engine):
    result = engine.valuate(whitefield())
    assert result["market_rate_source"] == "listing_locality_median"
    assert result["market_rate_sample_size"] >= 10
    expected = result["market_rate_sqft"] * 1200 / 100000
    assert abs(result["fair_market_value_lakhs"] - expected) < 0.05
    assert result["lending_value_lakhs"] == result["fair_market_value_lakhs"]
    assert result["government_circle_value_lakhs"] is None
    assert result["underwriting_channel"].startswith("GREEN")


def test_03_user_market_rate_overrides_locality_median(engine):
    result = engine.valuate(whitefield(market_rate_sqft=8000))
    assert result["market_rate_source"] == "user_supplied"
    assert result["market_rate_sqft"] == 8000
    assert abs(result["fair_market_value_lakhs"] - 96.0) < 0.05


def test_04_missing_locality_falls_back_to_city_median_and_is_flagged(engine):
    result = engine.valuate(whitefield(locality="Not A Real Locality XYZ"))
    assert result["market_rate_fallback_used"] is True
    assert result["market_rate_source"] == "listing_city_median_fallback"
    assert any("city median" in flag for flag in result["review_flags"])


def test_05_circular_rate_is_not_a_silent_market_rate(engine):
    result = engine.valuate(whitefield(circle_rate_sqft=4000))
    assert result["market_rate_source"] == "listing_locality_median"
    assert result["circular_rate_sqft"] == 4000
    assert result["fair_market_value_lakhs"] != result["government_circle_value_lakhs"]


def test_06_market_below_circular_does_not_raise_value(engine):
    plain = engine.valuate(whitefield())
    flagged = engine.valuate(whitefield(circle_rate_sqft=20000))
    assert flagged["market_below_circular"] is True
    assert flagged["fair_market_value_lakhs"] == plain["fair_market_value_lakhs"]
    assert flagged["underwriting_channel"].startswith("RED")


def test_07_market_far_above_circular_is_review(engine):
    result = engine.valuate(whitefield(circle_rate_sqft=2000))
    assert result["market_far_above_circular"] is True
    assert result["underwriting_channel"].startswith("AMBER")
    assert result["fair_market_value_lakhs"] == engine.valuate(whitefield())["fair_market_value_lakhs"]


def test_08_under_construction_is_referred(engine):
    result = engine.valuate(whitefield(
        locality="Electronics City Phase 1",
        under_construction=1,
        ready_to_move=0,
        rera_approved=0,
    ))
    assert result["underwriting_channel"].startswith("RED")


def test_09_invalid_area_rejected(engine):
    with pytest.raises(ValueError):
        engine.valuate(whitefield(carpet_sqft=0))


def test_10_conformal_interval_contains_model_estimate(engine):
    result = engine.valuate(whitefield())
    assert result["conf_lower_lakhs"] <= result["model_pred_lakhs"] <= result["conf_upper_lakhs"]


def test_11_api_health_and_valuate(api_client):
    health = api_client.get("/api/v1/health")
    assert health.status_code == 200
    assert "listing" in health.json()["data_status"]
    response = api_client.post("/api/v1/valuate", json=whitefield())
    assert response.status_code == 200
    body = response.json()
    assert body["market_rate_sample_size"] >= 10
    assert body["lending_value_lakhs"] == body["loaded_market_value_lakhs"]


def test_13_lender_policy_loading_is_applied_to_market_rate(engine):
    plain = engine.valuate(whitefield())
    loaded = engine.valuate(whitefield(parking=1))
    assert loaded["total_loading_pct"] == 1.0
    assert loaded["fair_market_value_lakhs"] > plain["fair_market_value_lakhs"]
    assert loaded["loading_breakdown"][0]["basis"].startswith("lender policy")


def test_14_cross_check_explanation_matches_model(engine):
    result = engine.valuate(whitefield())
    explanation = engine.explain_cross_check(whitefield())
    assert explanation["explains"] == "random_forest_cross_check"
    assert abs(explanation["prediction_lakhs"] - result["model_pred_lakhs"]) < 0.02
    assert abs(explanation["contribution_sum_lakhs"] - explanation["prediction_lakhs"]) < 0.05
    assert len(explanation["rows"]) == 8
    assert result["decision_rule"].startswith("No risk or review flag")


def test_12_metrics_file_records_real_holdouts():
    import json
    path = os.path.join(os.path.dirname(__file__), "..", "models", "model_metrics.json")
    metrics = json.load(open(path))
    assert metrics["combined_rows_after_adjusted_filter"] > 30000
    final = json.load(open(os.path.join(os.path.dirname(__file__), "..", "models", "grouped_final.json")))
    assert final["deployed_cross_check"] == "random_forest"
    assert final["final_test"]["random_forest"]["MdAPE"] < final["final_test"]["baseline_city_fallback"]["MdAPE"]
    assert metrics["chosen_model"] == "extra_trees"
    assert metrics["random_holdout"]["extra_trees"]["metrics"]["MdAPE"] > 0
    assert metrics["locality_grouped_holdout"]["extra_trees"]["metrics"]["MdAPE"] > 0
    assert metrics["random_holdout"]["locality_median_baseline"]["metrics"]["MdAPE"] > 0
