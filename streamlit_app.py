"""Presentation demo for Hero Housing collateral review.

The headline number is the loaded locality Market Rate.
The random forest is a cross-check, not the collateral value.
"""

import json
import os
import sys

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from engine import HeroValEngine

ROOT = os.path.dirname(os.path.abspath(__file__))

st.set_page_config(page_title="HeroVal collateral review", layout="wide")


@st.cache_resource
def load_engine():
    return HeroValEngine()


@st.cache_data
def load_results():
    with open(os.path.join(ROOT, "models", "grouped_final.json")) as handle:
        return json.load(handle)


engine = load_engine()
results = load_results()
rf = results["final_test"]["random_forest"]
baseline = results["final_test"]["baseline_city_fallback"]
coverage = results["intervals"]["coverage_pct"]

PRESETS = {
    "Whitefield, Bangalore — desk review": {
        "city": "Bangalore", "locality": "Whitefield", "carpet_sqft": 1200, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
        "floor": 4, "total_floors": 12, "age_years": 3.0, "amenities_score": 8,
        "parking": True, "corner": False, "view": False, "circle": 0.0,
    },
    "Thane West, Mumbai — desk review": {
        "city": "Mumbai", "locality": "Thane West", "carpet_sqft": 900, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
        "floor": 4, "total_floors": 12, "age_years": 3.0, "amenities_score": 8,
        "parking": True, "corner": False, "view": False, "circle": 0.0,
    },
    "Whitefield with a low Circular Rate — review": {
        "city": "Bangalore", "locality": "Whitefield", "carpet_sqft": 1200, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
        "floor": 4, "total_floors": 12, "age_years": 3.0, "amenities_score": 8,
        "parking": True, "corner": False, "view": False, "circle": 2000.0,
    },
    "Electronics City Phase 1 — refer for physical valuation": {
        "city": "Bangalore", "locality": "Electronics City Phase 1", "carpet_sqft": 1100, "bhk": 2,
        "rera_approved": 0, "ready_to_move": 0, "under_construction": 1, "resale": 0,
        "floor": 2, "total_floors": 8, "age_years": 0.0, "amenities_score": 4,
        "parking": False, "corner": False, "view": False, "circle": 0.0,
    },
    "Whitefield below an example Circular Rate — refer": {
        "city": "Bangalore", "locality": "Whitefield", "carpet_sqft": 1200, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
        "floor": 4, "total_floors": 12, "age_years": 3.0, "amenities_score": 8,
        "parking": True, "corner": False, "view": False, "circle": 15000.0,
    },
    "Jagatpura, Jaipur — desk review": {
        "city": "Jaipur", "locality": "Jagatpura", "carpet_sqft": 1100, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
        "floor": 4, "total_floors": 10, "age_years": 3.0, "amenities_score": 8,
        "parking": True, "corner": False, "view": False, "circle": 0.0,
    },
}

st.title("HeroVal collateral review")
st.caption(
    "Decision support for Hero Housing Finance. "
    "Listing prices are not registered sale-deed prices. "
    "This tool does not replace an empanelled valuer and does not sanction a loan."
)

preset_name = st.sidebar.selectbox("Example file", list(PRESETS))
preset = PRESETS[preset_name]
key = preset_name

cities = engine.list_cities()
city = st.sidebar.selectbox("City", cities, index=cities.index(preset["city"]), key=f"city-{key}")
localities = [row["locality"] for row in engine.list_localities(city)]
default_locality = preset["locality"] if preset["locality"] in localities else localities[0]
counts = {row["locality"]: row["sample_size"] for row in engine.list_localities(city)}
locality = st.sidebar.selectbox(
    "Locality",
    localities,
    index=localities.index(default_locality),
    format_func=lambda name: f"{name} ({counts.get(name, 0)})",
    key=f"loc-{key}",
)
sqft = st.sidebar.number_input("Listed area (sq.ft)", min_value=300.0, value=float(preset["carpet_sqft"]), key=f"sqft-{key}")
bhk = st.sidebar.number_input("BHK", min_value=1, max_value=10, value=int(preset["bhk"]), key=f"bhk-{key}")
rera = st.sidebar.checkbox("RERA registered", value=bool(preset["rera_approved"]), key=f"rera-{key}")
ready = st.sidebar.checkbox("Ready to move", value=bool(preset["ready_to_move"]), key=f"ready-{key}")
under = st.sidebar.checkbox("Under construction", value=bool(preset["under_construction"]), key=f"under-{key}")
resale = st.sidebar.checkbox("Resale", value=bool(preset["resale"]), key=f"resale-{key}")
floor = st.sidebar.number_input("Floor", min_value=0, value=int(preset["floor"]), key=f"floor-{key}")
total_floors = st.sidebar.number_input("Total floors", min_value=1, value=int(preset["total_floors"]), key=f"floors-{key}")
age = st.sidebar.number_input("Age (years)", min_value=0.0, value=float(preset["age_years"]), key=f"age-{key}")
amenities = st.sidebar.slider("Amenities score", 0, 10, int(preset["amenities_score"]), key=f"amen-{key}")
parking = st.sidebar.checkbox("Parking", value=bool(preset["parking"]), key=f"park-{key}")
corner = st.sidebar.checkbox("Corner or wide frontage", value=bool(preset["corner"]), key=f"corner-{key}")
view = st.sidebar.checkbox("View", value=bool(preset["view"]), key=f"view-{key}")
market_override = st.sidebar.number_input("Market Rate override (₹/sq.ft, optional)", min_value=0.0, value=0.0, key=f"mkt-{key}")
circle = st.sidebar.number_input(
    "Circular Rate (₹/sq.ft, optional example input)",
    min_value=0.0,
    value=float(preset["circle"]),
    key=f"circle-{key}",
)

payload = {
    "city": city,
    "locality": locality,
    "carpet_sqft": sqft,
    "bhk": int(bhk),
    "rera_approved": int(rera),
    "ready_to_move": int(ready),
    "under_construction": int(under),
    "resale": int(resale),
    "floor": int(floor),
    "total_floors": int(total_floors),
    "age_years": float(age),
    "amenities_score": int(amenities),
    "parking": int(parking),
    "corner_or_frontage": int(corner),
    "view": int(view),
}
if market_override > 0:
    payload["market_rate_sqft"] = market_override
if circle > 0:
    payload["circle_rate_sqft"] = circle

try:
    result = engine.valuate(payload)
except Exception as exc:
    st.error(str(exc))
    st.stop()

channel = result["underwriting_channel"]
if channel.startswith("GREEN"):
    decision = "Desk review candidate. A physical valuation is still available."
elif channel.startswith("AMBER"):
    decision = "Review before sanction."
else:
    decision = "Refer for physical valuation."

st.subheader(decision)
c1, c2, c3 = st.columns(3)
c1.metric("Collateral value", f"₹{result['lending_value_lakhs']:.2f} lakhs")
c2.metric("Locality Market Rate", f"₹{result['market_rate_sqft']:,.0f} / sq.ft")
sample = result["market_rate_sample_size"]
c3.metric("Listings behind that rate", "Entered by user" if sample is None else f"{sample}")

st.write(
    f"Collateral value equals the loaded Market Rate: "
    f"₹{result['market_rate_sqft']:,.0f} × {result['carpet_sqft']:,.0f} sq.ft, "
    f"then {result['total_loading_pct']:+.1f}% for the lender policy loadings below."
)
if result["market_rate_fallback_used"]:
    st.warning("This locality has fewer than 10 cleaned listings, so the city median rate was used and flagged.")

st.markdown("**Why this value**")
st.write(
    "The Market Rate is the median HPI-adjusted listing price per sq.ft in this locality. "
    "Loadings are a lender policy schedule, to be calibrated with Hero Housing valuation data. "
    "They are not estimated from the listing files and they are not an official circular."
)
st.dataframe(
    [
        {
            "Loading": row["factor"],
            "Percent": row["loading_pct"],
            "Amount (₹ lakhs)": row.get("loading_lakhs"),
        }
        for row in result["loading_breakdown"]
    ],
    hide_index=True,
    width="stretch",
)

if result.get("circular_note"):
    st.info("No Circular Rate was entered, so the stamp-duty comparison was not applied. Enter a published guidance value to run that check.")
if result["government_circle_value_lakhs"] is not None:
    st.write(f"Circular Value, statutory reference only: ₹{result['government_circle_value_lakhs']:.2f} lakhs.")
if result["market_below_circular"]:
    st.error(result["market_below_circular_flag_text"])
if result["market_far_above_circular"]:
    st.warning("The loaded Market Value is more than 1.5 times the Circular Value. Review before sanction.")
    result["review_flags"] = [flag for flag in result["review_flags"] if "1.5" not in flag]

st.markdown("**Model cross-check**")
st.write(
    f"Random forest estimate: ₹{result['model_pred_lakhs']:.2f} lakhs. "
    f"Calibrated range: ₹{result['conf_lower_lakhs']:.2f} to ₹{result['conf_upper_lakhs']:.2f} lakhs. "
    f"On localities held out of training, that range covered {coverage:.0f}% of listing prices. "
    "It is a cross-check on the collateral value, not a substitute for it."
)
st.caption(
    "Cross-check inputs: listed area, nearby comparable rate, BHK, city tier, latitude, longitude, "
    "distance to those comparables, and RERA."
)

for flag in result["risk_flags"] + result["review_flags"]:
    st.write(f"- {flag}")

with st.expander("Data, accuracy, and limits"):
    st.write(result["data_note"])
    st.write(
        f"On the untouched locality-grouped test, the random-forest cross-check MdAPE was {rf['MdAPE']}% "
        f"and MAPE was {rf['MAPE']}%. The locality or city median baseline MdAPE was {baseline['MdAPE']}% "
        f"and MAPE was {baseline['MAPE']}%. The forest was better on MdAPE and worse on MAPE, "
        "so the collateral value stays the loaded Market Rate."
    )
    st.write(
        "Sources: House Price Prediction Challenge listings, Kaggle, GPL-2; "
        "Bengaluru House Price Data, Kaggle, CC0; RBI House Price Index, adjusted to Q2 FY2026-27. "
        "A production model would use registered deeds and Hero Housing valuation history."
    )
