import pytest
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../app")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from engine import HeroValEngine
from fastapi.testclient import TestClient
from main import app

@pytest.fixture(scope="module")
def engine():
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    eng = HeroValEngine(
        model_path=os.path.join(base_dir, "models", "heroval_lightgbm.pkl"),
        calib_path=os.path.join(base_dir, "models", "conformal_calib.json")
    )
    # Warm up model JIT / threadpool
    eng.valuate({"city": "Bengaluru", "micro_market": "Bengaluru_Whitefield", "carpet_sqft": 1000})
    return eng

@pytest.fixture(scope="module")
def api_client():
    return TestClient(app)

# TEST 1: Data Pipeline & Feature Schema
def test_01_data_pipeline_and_feature_schema(engine):
    """Test 1: Verify data pipeline ingestion, H3 spatial indexing, and schema validity."""
    assert len(engine.micro_markets) >= 8, "Expected at least 8 micro-markets across India"
    assert "Bengaluru_Whitefield" in engine.micro_markets
    assert "Mumbai_BandraWest" in engine.micro_markets
    assert "NCR_DwarkaExpressway" in engine.micro_markets
    assert "Jaipur_VaishaliNagar" in engine.micro_markets
    
    assert "carpet_sqft" in engine.feature_cols
    assert "road_width_ft" in engine.feature_cols
    assert "dist_metro_km" in engine.feature_cols
    assert "rera_approved" in engine.feature_cols
    assert "circle_rate_sqft" in engine.feature_cols

# TEST 2: Model Inference & Sub-Second Latency
def test_02_model_inference_and_latency(engine):
    """Test 2: Verify model generates accurate predictions with sub-second inference latency."""
    prop = {
        "city": "Bengaluru",
        "micro_market": "Bengaluru_Whitefield",
        "property_type": "Apartment",
        "carpet_sqft": 1420,
        "bhk": 3,
        "floor": 7,
        "total_floors": 16,
        "age_years": 2.5,
        "road_width_ft": 50,
        "dist_metro_km": 0.8,
        "amenities_score": 9,
        "rera_approved": 1
    }
    
    t0 = time.time()
    res = engine.valuate(prop)
    elapsed_ms = (time.time() - t0) * 1000
    
    assert elapsed_ms < 500.0, f"Inference took {elapsed_ms:.2f}ms, expected sub-second (< 500ms)"
    fmv = res["valuation_output"]["fair_market_value_lakhs"]
    assert 120.0 <= fmv <= 180.0, f"Loaded Market Valuation ₹{fmv}L out of expected range for Whitefield 1420 sqft"
    assert res["valuation_output"]["rate_per_sqft_inr"] > 8000
    assert res["valuation_output"]["valuation_method"] == "loaded_market_rate"

# TEST 3: Conformal Prediction Bounds & Statistical Coverage Guarantee
def test_03_conformal_prediction_bounds(engine):
    """Test 3: Verify Inductive Conformal Prediction produces valid 90% confidence bounds."""
    prop = {
        "city": "Mumbai",
        "micro_market": "Mumbai_BandraWest",
        "property_type": "Commercial_Retail",
        "carpet_sqft": 550,
        "bhk": 0,
        "floor": 0,
        "total_floors": 4,
        "age_years": 8.0,
        "road_width_ft": 60,
        "dist_metro_km": 1.5,
        "amenities_score": 6,
        "rera_approved": 1
    }
    res = engine.valuate(prop)
    conf = res["conformal_confidence"]
    val = res["valuation_output"]
    
    lower = conf["lower_bound_lakhs"]
    upper = conf["upper_bound_lakhs"]
    model_fmv = val["model_estimated_value_lakhs"]
    loaded_fmv = val["fair_market_value_lakhs"]
    
    assert lower > 0, "Lower bound must be strictly positive"
    assert lower < model_fmv < upper, f"Conformal bounds violation: {lower} < {model_fmv} < {upper}"
    assert loaded_fmv > 0
    assert conf["interval_applies_to"] == "model_estimated_value_lakhs"
    assert conf["margin_error_pct"] > 0
    assert "90%" in conf["coverage_guarantee"]
    assert "synthetic" in conf["coverage_guarantee"].lower()

# TEST 4: Statutory Mortgage Metrics (NHB/RBI Requirements)
def test_04_statutory_mortgage_metrics(engine):
    """Test 4: Verify NHB/RBI statutory collateral metrics (RV, FSV, Circular Value reference)."""
    prop = {
        "city": "Delhi-NCR",
        "micro_market": "NCR_DwarkaExpressway",
        "property_type": "Apartment",
        "carpet_sqft": 1850,
        "bhk": 3,
        "floor": 14,
        "total_floors": 28,
        "age_years": 1.0,
        "road_width_ft": 80,
        "dist_metro_km": 2.1,
        "amenities_score": 9,
        "rera_approved": 1
    }
    res = engine.valuate(prop)
    v = res["valuation_output"]
    
    fmv = v["fair_market_value_lakhs"]
    rv = v["realizable_value_lakhs"]
    fsv = v["forced_sale_value_lakhs"]
    
    assert rv < fmv, "Realizable value must be discounted relative to FMV for 90-day liquidation"
    assert fsv < rv, "Forced Sale Value must be more conservative than Realizable Value"
    assert round(rv / fmv, 2) == 0.88, "RV should be calibrated at 88% of FMV"
    assert round(fsv / fmv, 2) == 0.72, "FSV should be calibrated at 72% of FMV"
    assert v["market_to_circle_ratio"] > 1.0, "Market price should exceed circle rate baseline"

# TEST 5: TreeSHAP Rupee-Value Explainability Waterfall
def test_05_treeshap_explainability_waterfall(engine):
    """Test 5: Verify explainability waterfall decomposes valuation into auditable Rupee impacts."""
    prop = {
        "city": "Jaipur",
        "micro_market": "Jaipur_VaishaliNagar",
        "property_type": "Independent_House",
        "carpet_sqft": 2400,
        "bhk": 4,
        "floor": 1,
        "total_floors": 2,
        "age_years": 5.0,
        "road_width_ft": 40,
        "dist_metro_km": 3.8,
        "amenities_score": 6,
        "rera_approved": 1
    }
    res = engine.valuate(prop)
    waterfall = res["explainability_waterfall"]
    
    assert len(waterfall) >= 7, "Expected at least 7 explainability factors"
    factors = {item["factor"]: item["impact_lakhs"] for item in waterfall}
    
    assert "Unloaded Market Rate Base" in factors
    assert "Road Width / Frontage" in factors
    assert "Building Age / Depreciation" in factors
    assert "RERA / Title" in factors
    assert factors["Building Age / Depreciation"] <= 0
    assert res["loading_breakdown"]["loading_base"] == "market_rate"

# TEST 6: Hero Housing Credit Decision Engine (Green STP vs Red Trigger)
def test_06_hero_housing_credit_decision_engine(engine):
    """Test 6: Verify automated credit decisioning triggers (Green STP vs Red Channel)."""
    p1 = {
        "city": "Bengaluru", "micro_market": "Bengaluru_Whitefield", "property_type": "Apartment",
        "carpet_sqft": 1420, "bhk": 3, "floor": 7, "total_floors": 16, "age_years": 2.5,
        "road_width_ft": 50, "dist_metro_km": 0.8, "amenities_score": 9, "rera_approved": 1, "flood_hazard_score": 1
    }
    res1 = engine.valuate(p1)
    # Whitefield prototype Loaded Market Value is more than 1.5x Circular Value, so it is flagged for review.
    assert res1["valuation_output"]["market_far_above_circular"] is True
    assert res1["lender_underwriting_decision"]["decision_code"] == "DESKTOP_REVIEW"
    assert res1["lender_underwriting_decision"]["recommended_ltv_pct"] == 70
    assert res1["valuation_output"]["fair_market_value_lakhs"] == res1["valuation_output"]["loaded_market_value_lakhs"]
    
    p2 = {
        "city": "Bengaluru", "micro_market": "Bengaluru_ElectronicCity", "property_type": "Independent_House",
        "carpet_sqft": 1600, "bhk": 3, "floor": 1, "total_floors": 2, "age_years": 14.0,
        "road_width_ft": 16, "dist_metro_km": 7.5, "amenities_score": 3, "rera_approved": 0, "flood_hazard_score": 4
    }
    res2 = engine.valuate(p2)
    assert res2["lender_underwriting_decision"]["decision_code"] == "PHYSICAL_INSPECT"
    assert res2["lender_underwriting_decision"]["recommended_ltv_pct"] <= 65
    assert len(res2["lender_underwriting_decision"]["risk_flags"]) >= 2

# TEST 7: Full REST API Endpoints & Serialization
def test_07_api_endpoints_and_serialization(api_client):
    """Test 7: Verify FastAPI REST endpoints return HTTP 200 and serialize properly."""
    assert api_client.get("/api/v1/health").status_code == 200
    assert api_client.get("/api/v1/presets").status_code == 200
    assert api_client.get("/api/v1/benchmarks").status_code == 200
    
    payload = {
        "city": "Pune", "micro_market": "Pune_Hinjawadi", "property_type": "Apartment",
        "carpet_sqft": 980, "bhk": 2, "floor": 5, "total_floors": 12, "age_years": 4.0,
        "road_width_ft": 35, "dist_metro_km": 1.2, "amenities_score": 8, "rera_approved": 1
    }
    r = api_client.post("/api/v1/valuate", json=payload)
    assert r.status_code == 200
    data = r.json()
    assert "valuation_output" in data
    assert "conformal_confidence" in data
    assert "lender_underwriting_decision" in data
    assert "loading_breakdown" in data
    assert data["valuation_output"]["valuation_method"] == "loaded_market_rate"


WHITEFIELD = {
    "city": "Bengaluru",
    "micro_market": "Bengaluru_Whitefield",
    "property_type": "Apartment",
    "carpet_sqft": 1420,
    "bhk": 3,
    "floor": 7,
    "total_floors": 16,
    "age_years": 2.5,
    "road_width_ft": 50,
    "dist_metro_km": 0.8,
    "amenities_score": 9,
    "rera_approved": 1,
    "satellite_ndvi": 0.42,
    "satellite_density": 0.68,
    "satellite_rooftop": 5,
    "flood_hazard_score": 1,
}


def test_08_loadings_are_calculated_on_market_rate_not_circular_rate(engine):
    """Loadings must scale with Market Rate. Changing Circular Rate must not change loading amounts."""
    base = engine.valuate(WHITEFIELD)
    higher_market = dict(WHITEFIELD)
    higher_market["market_rate_sqft"] = 10000
    higher = engine.valuate(higher_market)

    changed_circle = dict(WHITEFIELD)
    changed_circle["circle_rate_sqft"] = 4000
    circle_changed = engine.valuate(changed_circle)

    assert base["loading_breakdown"]["loading_base"] == "market_rate"
    assert higher["valuation_output"]["total_loading_lakhs"] > base["valuation_output"]["total_loading_lakhs"]
    assert circle_changed["valuation_output"]["total_loading_lakhs"] == base["valuation_output"]["total_loading_lakhs"]
    assert circle_changed["valuation_output"]["fair_market_value_lakhs"] == base["valuation_output"]["fair_market_value_lakhs"]
    assert circle_changed["valuation_output"]["government_circle_value_lakhs"] != base["valuation_output"]["government_circle_value_lakhs"]

    amenities = next(item for item in higher["loading_breakdown"]["loadings"] if item["key"] == "amenities")
    expected = round((0.10 * 10000 * 1420) / 100000.0, 2)
    assert amenities["amount_lakhs"] == expected
    assert amenities["calculated_on"] == "market_rate"


def test_09_missing_market_rate_uses_flagged_fallback_not_circular_rate(engine):
    res = engine.valuate(WHITEFIELD)
    val = res["valuation_output"]
    assert val["market_rate_fallback_used"] is True
    assert val["market_rate_source"] == "prototype_micro_market_baseline"
    assert val["market_rate_sqft"] == 8200
    assert val["market_rate_sqft"] != val["circular_rate_sqft"]
    assert "FLAGGED FALLBACK" in val["market_rate_note"]
    assert val["circular_value_includes_loadings"] is False
    assert val["government_circle_value_lakhs"] == round((5800 * 1420) / 100000.0, 2)


def test_10_circular_rate_is_not_a_silent_market_rate_substitute():
    from loadings import MarketRateUnavailableError, resolve_market_rate

    with pytest.raises(MarketRateUnavailableError):
        resolve_market_rate({"circle_rate_sqft": 5800}, {"circle_rate": 5800})


def test_11_incorrect_circular_loading_is_only_a_labelled_comparison(engine):
    res = engine.valuate(WHITEFIELD)
    val = res["valuation_output"]
    assert val["incorrect_circular_loaded_value_lakhs"] < val["loaded_market_value_lakhs"]
    assert val["fair_market_value_lakhs"] == val["loaded_market_value_lakhs"]
    assert val["fair_market_value_lakhs"] != val["incorrect_circular_loaded_value_lakhs"]
    assert "Market Rate" in val["relationship"]
    assert val["fair_market_value_lakhs"] == val["lending_value_lakhs"]
    assert "never raised" in val["relationship"]


ELECTRONIC_CITY = {
    "city": "Bengaluru",
    "micro_market": "Bengaluru_ElectronicCity",
    "property_type": "Independent_House",
    "carpet_sqft": 1600,
    "bhk": 3,
    "floor": 1,
    "total_floors": 2,
    "age_years": 14.0,
    "road_width_ft": 16,
    "dist_metro_km": 7.5,
    "amenities_score": 3,
    "rera_approved": 0,
    "satellite_ndvi": 0.20,
    "satellite_density": 0.78,
    "satellite_rooftop": 2,
    "flood_hazard_score": 4,
}


def test_12_market_below_circular_flags_and_does_not_raise_fmv(engine):
    res = engine.valuate(ELECTRONIC_CITY)
    val = res["valuation_output"]
    flags = res["lender_underwriting_decision"]["risk_flags"]
    assert val["loaded_market_value_lakhs"] < val["government_circle_value_lakhs"]
    assert val["fair_market_value_lakhs"] == val["loaded_market_value_lakhs"]
    assert val["lending_value_lakhs"] == val["loaded_market_value_lakhs"]
    assert val["fair_market_value_lakhs"] != val["government_circle_value_lakhs"]
    assert val["market_below_circular"] is True
    assert any("market below circular rate" in flag for flag in flags)
    assert res["lender_underwriting_decision"]["decision_code"] == "PHYSICAL_INSPECT"


def test_13_market_far_above_circular_is_flagged_for_review(engine):
    res = engine.valuate(WHITEFIELD)
    val = res["valuation_output"]
    review_flags = res["lender_underwriting_decision"]["review_flags"]
    assert val["loaded_to_circular_ratio"] > val["gap_thresholds"]["market_far_above_circular_ratio"]
    assert val["market_far_above_circular"] is True
    assert any("more than 1.5x circular value" in flag for flag in review_flags)
    assert val["fair_market_value_lakhs"] == val["loaded_market_value_lakhs"]


def test_14_gap_thresholds_are_configurable(engine):
    relaxed = dict(WHITEFIELD)
    relaxed["market_rate_sqft"] = 8200
    relaxed["market_far_above_circular_ratio"] = 3.0
    res = engine.valuate(relaxed)
    assert res["valuation_output"]["market_far_above_circular"] is False
    assert res["valuation_output"]["gap_thresholds"]["market_far_above_circular_ratio"] == 3.0
    assert res["valuation_output"]["market_rate_fallback_used"] is False
    assert res["lender_underwriting_decision"]["decision_code"] == "APPROVE_STP"


def test_15_conformal_interval_contains_model_estimate_even_below_circular(engine):
    res = engine.valuate(ELECTRONIC_CITY)
    conf = res["conformal_confidence"]
    model_fmv = res["valuation_output"]["model_estimated_value_lakhs"]
    assert conf["lower_bound_lakhs"] <= model_fmv <= conf["upper_bound_lakhs"]
    assert res["valuation_output"]["fair_market_value_lakhs"] == res["valuation_output"]["loaded_market_value_lakhs"]


def test_16_invalid_floor_and_area_are_rejected(engine):
    bad_floor = dict(WHITEFIELD)
    bad_floor["floor"] = 20
    bad_floor["total_floors"] = 10
    with pytest.raises(ValueError):
        engine.valuate(bad_floor)
    bad_area = dict(WHITEFIELD)
    bad_area["carpet_sqft"] = 0
    with pytest.raises(ValueError):
        engine.valuate(bad_area)


def test_17_missing_market_rate_is_flagged_for_review(engine):
    res = engine.valuate(WHITEFIELD)
    assert res["valuation_output"]["market_rate_fallback_used"] is True
    assert any("Market Rate was not supplied" in flag for flag in res["lender_underwriting_decision"]["review_flags"])
    assert res["lender_underwriting_decision"]["decision_code"] != "APPROVE_STP"
