"""Streamlit demo for HeroVal collateral decision support.

Market Rates come from real listing medians. Listing prices are not deeds.
Circular Rate is entered by the user; none is invented.
"""

import os
import sys

import streamlit as st

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from engine import HeroValEngine

st.set_page_config(page_title="HeroVal-AI", layout="wide")


@st.cache_resource
def load_engine():
    return HeroValEngine()


engine = load_engine()
metrics = engine.benchmark

st.title("HeroVal-AI collateral decision support")
st.caption(
    "Trained and checked on real Indian listing prices. "
    "Listing / asking prices are not registered sale-deed prices. "
    "This tool does not replace an empanelled valuer."
)

import json
final = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "grouped_final.json")))
st.info(
    f"Combined cleaned listings after the HPI adjustment: {metrics['combined_rows_after_adjusted_filter']:,}. "
    f"Prices are index-adjusted with the RBI House Price Index to Q2 FY2026-27. "
    f"On the untouched locality-grouped test, the random-forest cross-check MdAPE is "
    f"{final['final_test']['random_forest']['MdAPE']}% and the locality/city median baseline is "
    f"{final['final_test']['baseline_city_fallback']['MdAPE']}%. "
    "The reported collateral value stays the loaded Market Rate. The model is a cross-check. "
    f"The nominal 90% band covered {final['intervals']['coverage_pct']}% of that grouped test."
)

PRESETS = {
    "Bangalore Whitefield — desk candidate": {
        "city": "Bangalore", "locality": "Whitefield", "carpet_sqft": 1200, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
    },
    "Mumbai Thane West — enter a Circular Rate to review the gap": {
        "city": "Mumbai", "locality": "Thane West", "carpet_sqft": 900, "bhk": 2,
        "rera_approved": 1, "ready_to_move": 1, "under_construction": 0, "resale": 1,
    },
    "Bangalore Electronics City Phase 1 — under construction, refer": {
        "city": "Bangalore", "locality": "Electronics City Phase 1", "carpet_sqft": 1100, "bhk": 2,
        "rera_approved": 0, "ready_to_move": 0, "under_construction": 1, "resale": 0,
    },
}

preset_name = st.sidebar.selectbox("Preset", list(PRESETS))
preset = PRESETS[preset_name]
city = st.sidebar.selectbox("City", engine.list_cities(), index=engine.list_cities().index(preset["city"]))
localities = [row["locality"] for row in engine.list_localities(city)]
default_locality = preset["locality"] if preset["locality"] in localities else localities[0]
locality = st.sidebar.selectbox("Locality", localities, index=localities.index(default_locality))
sqft = st.sidebar.number_input("Area (sq.ft, as listed)", min_value=300.0, value=float(preset["carpet_sqft"]))
bhk = st.sidebar.number_input("BHK", min_value=1, max_value=10, value=int(preset["bhk"]))
rera = st.sidebar.checkbox("RERA registered", value=bool(preset["rera_approved"]))
ready = st.sidebar.checkbox("Ready to move", value=bool(preset["ready_to_move"]))
under = st.sidebar.checkbox("Under construction", value=bool(preset["under_construction"]))
resale = st.sidebar.checkbox("Resale", value=bool(preset["resale"]))
floor = st.sidebar.number_input("Floor", min_value=0, value=4)
total_floors = st.sidebar.number_input("Total floors", min_value=1, value=12)
age = st.sidebar.number_input("Age (years)", min_value=0.0, value=3.0)
amenities = st.sidebar.slider("Amenities score", 0, 10, 8)
parking = st.sidebar.checkbox("Parking", value=True)
corner = st.sidebar.checkbox("Corner or wide frontage", value=False)
view = st.sidebar.checkbox("View", value=False)
market_override = st.sidebar.number_input("Market Rate override (₹/sq.ft, optional)", min_value=0.0, value=0.0)
circle = st.sidebar.number_input(
    "Circular Rate (₹/sq.ft, optional — enter a published guidance value)",
    min_value=0.0,
    value=0.0,
)

payload = {
    "city": city,
    "locality": locality,
    "carpet_sqft": sqft,
    "bhk": bhk,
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

result = engine.valuate(payload)
sample = result["market_rate_sample_size"]
st.subheader(result["underwriting_channel"])
c1, c2, c3, c4 = st.columns(4)
c1.metric("Loaded Market Value", f"₹{result['loaded_market_value_lakhs']:.2f} L")
c2.metric("Lending value", f"₹{result['lending_value_lakhs']:.2f} L")
c3.metric("Market Rate", f"₹{result['market_rate_sqft']:,.0f}/sq.ft")
c4.metric("Locality sample", "user rate" if sample is None else f"{sample} listings")

st.write(
    f"Source: {result['market_rate_source']}. "
    f"Loaded Market Value = Market Rate × area × (1 + loadings). "
    f"Applied loading: {result['total_loading_pct']}%."
)
st.write(result["data_note"])
st.write("Loading table — lender policy schedule, to be calibrated with Hero Housing valuation data. Not estimated from the listing files and not an official circular.")
st.table([
    {"Factor": row["factor"], "Loading %": row["loading_pct"], "Amount (₹ Lakhs)": row.get("loading_lakhs")}
    for row in result["loading_breakdown"]
])
if result.get("circular_note"):
    st.warning(result["circular_note"])
if result["government_circle_value_lakhs"] is not None:
    st.write(f"Circular Value (statutory reference only): ₹{result['government_circle_value_lakhs']:.2f} L")
if result["market_below_circular"]:
    st.error(result["market_below_circular_flag_text"])
if result["market_far_above_circular"]:
    st.warning("Loaded Market Value is more than 1.5× the supplied Circular Value. Review before sanction.")

st.write(
    f"Random forest cross-check: ₹{result['model_pred_lakhs']:.2f} L "
    f"(90% listing band ₹{result['conf_lower_lakhs']:.2f}–{result['conf_upper_lakhs']:.2f} L)."
)
for flag in result["risk_flags"] + result["review_flags"]:
    st.write(f"- {flag}")

st.caption(
    "Data: House Price Prediction Challenge training file, Kaggle, GPL-2, "
    "https://www.kaggle.com/datasets/anmolkumar/house-price-prediction-challenge. "
    "Downloaded from a public GitHub mirror because the Kaggle download endpoint required authentication. "
    "Bengaluru House Price Data (CC0) was also downloaded and is documented in data/SOURCE.md; "
    "it is not mixed into this rate table."
)
