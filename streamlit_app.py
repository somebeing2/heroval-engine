import streamlit as st
import pandas as pd
import os
import sys
import h3
import folium
from streamlit_folium import st_folium
import plotly.express as px

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "app"))
from engine import HeroValEngine

# Page Configuration
st.set_page_config(
    page_title="HeroVal-AI | Digital Property Valuation Engine",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-header {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        color: white;
        padding: 1.25rem 1.75rem;
        border-radius: 10px;
        border-bottom: 4px solid #E31E24;
        margin-bottom: 1.25rem;
    }
    .metric-card {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 1rem;
        text-align: center;
    }
    .stButton>button {
        background: linear-gradient(135deg, #E31E24 0%, #C1121F 100%);
        color: white;
        font-weight: 700;
        border: none;
        border-radius: 6px;
        padding: 0.5rem 1rem;
        width: 100%;
    }
    .decision-box {
        padding: 1.15rem;
        border-radius: 8px;
        margin-bottom: 1rem;
        border-left: 6px solid;
    }
    .decision-green { background-color: #ECFDF5; border-color: #10B981; color: #065F46; }
    .decision-amber { background-color: #FFFBEB; border-color: #F59E0B; color: #92400E; }
    .decision-red { background-color: #FFF1F2; border-color: #F43F5E; color: #9F1239; }
</style>
""", unsafe_allow_html=True)

# Load valuation engine
@st.cache_resource
def load_engine_resources():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return HeroValEngine(
        model_path=os.path.join(base_dir, "models", "heroval_lightgbm.pkl"),
        calib_path=os.path.join(base_dir, "models", "conformal_calib.json"),
    )

engine = load_engine_resources()
micro_markets = engine.micro_markets
q_90_rel = engine.q_90_rel
benchmarks = engine.calib_data["benchmark_summary"]

def format_inr(lakhs):
    sign = "-" if lakhs < 0 else ""
    amount = abs(lakhs)
    if amount >= 100:
        return f"{sign}₹{amount/100:.2f} Cr"
    return f"{sign}₹{amount:.2f} Lakhs"

# Presets Data
PRESETS = {
    "Select a preset...": None,
    "🏢 Bengaluru Whitefield 3BHK": {
        "city": "Bengaluru", "micro_market": "Bengaluru_Whitefield", "property_type": "Apartment",
        "carpet_sqft": 1420, "bhk": 3, "floor": 7, "total_floors": 16, "age_years": 2.5,
        "road_width_ft": 50, "dist_metro_km": 0.8, "amenities_score": 9, "rera_approved": 1,
        "satellite_ndvi": 0.42, "satellite_density": 0.68, "satellite_rooftop": 5, "flood_hazard_score": 1
    },
    "🏬 Mumbai Bandra West Boutique (Commercial Retail)": {
        "city": "Mumbai", "micro_market": "Mumbai_BandraWest", "property_type": "Commercial_Retail",
        "carpet_sqft": 550, "bhk": 0, "floor": 0, "total_floors": 4, "age_years": 8.0,
        "road_width_ft": 60, "dist_metro_km": 1.5, "amenities_score": 6, "rera_approved": 1,
        "satellite_ndvi": 0.18, "satellite_density": 0.92, "satellite_rooftop": 4, "flood_hazard_score": 1
    },
    "🏗️ Delhi-NCR Dwarka Expressway High-Rise": {
        "city": "Delhi-NCR", "micro_market": "NCR_DwarkaExpressway", "property_type": "Apartment",
        "carpet_sqft": 1850, "bhk": 3, "floor": 14, "total_floors": 28, "age_years": 1.0,
        "road_width_ft": 80, "dist_metro_km": 2.1, "amenities_score": 9, "rera_approved": 1,
        "satellite_ndvi": 0.35, "satellite_density": 0.55, "satellite_rooftop": 5, "flood_hazard_score": 1
    },
    "🏡 Jaipur Vaishali Nagar Villa (Tier-2 Hero Sweetspot)": {
        "city": "Jaipur", "micro_market": "Jaipur_VaishaliNagar", "property_type": "Independent_House",
        "carpet_sqft": 2400, "bhk": 4, "floor": 1, "total_floors": 2, "age_years": 5.0,
        "road_width_ft": 40, "dist_metro_km": 3.8, "amenities_score": 6, "rera_approved": 1,
        "satellite_ndvi": 0.28, "satellite_density": 0.62, "satellite_rooftop": 4, "flood_hazard_score": 1
    },
    "⚠️ Peripheral Unapproved Layout (Red Flag Trigger)": {
        "city": "Bengaluru", "micro_market": "Bengaluru_ElectronicCity", "property_type": "Independent_House",
        "carpet_sqft": 1600, "bhk": 3, "floor": 1, "total_floors": 2, "age_years": 14.0,
        "road_width_ft": 16, "dist_metro_km": 7.5, "amenities_score": 3, "rera_approved": 0,
        "satellite_ndvi": 0.20, "satellite_density": 0.78, "satellite_rooftop": 2, "flood_hazard_score": 4
    }
}

# Header Banner
st.markdown("""
<div class="main-header">
    <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap;">
        <div>
            <h1 style="margin: 0; font-size: 1.8rem; font-weight: 800;">HeroVal-AI: Digital Property Valuation Engine</h1>
            <p style="margin: 4px 0 0 0; color: #94A3B8; font-size: 0.95rem;">
                Hero Housing Fintech Challenge (Problem Statement 1) | Built for Hero Housing Finance Limited (HHFL)
            </p>
        </div>
        <div style="text-align: right; background: rgba(255,255,255,0.08); padding: 6px 14px; border-radius: 8px;">
            <span style="color: #38BDF8; font-weight: 800; font-size: 1.1rem;">Synthetic holdout</span> | 
            <span style="color: #34D399; font-weight: 800; font-size: 1.1rem;">Decision support</span> | 
            <span style="color: #F8FAFC; font-weight: 800; font-size: 1.1rem;">Not a valuer replacement</span>
        </div>
    </div>
</div>
""", unsafe_allow_html=True)

# Preset Selector Bar
selected_preset = st.selectbox("⚡ Quick-Load Representative Indian Real Estate Scenarios:", list(PRESETS.keys()))
p_defaults = PRESETS.get(selected_preset) or PRESETS["🏢 Bengaluru Whitefield 3BHK"]

# Sidebar Inputs
st.sidebar.header("📍 Property & Spatial Inputs")

cities = ["Bengaluru", "Mumbai", "Delhi-NCR", "Pune", "Hyderabad", "Jaipur", "Coimbatore", "Lucknow"]
city_default_idx = cities.index(p_defaults["city"]) if p_defaults["city"] in cities else 0
sel_city = st.sidebar.selectbox("City", cities, index=city_default_idx)

# Filter micro-markets for selected city
city_mm = [k for k, v in micro_markets.items() if v["city"] == sel_city]
mm_default_idx = city_mm.index(p_defaults["micro_market"]) if p_defaults["micro_market"] in city_mm else 0
sel_mm = st.sidebar.selectbox("Micro-Market Cluster", city_mm, index=mm_default_idx)

prop_types = ["Apartment", "Independent_House", "Commercial_Retail", "Commercial_Office"]
type_default_idx = prop_types.index(p_defaults["property_type"]) if p_defaults["property_type"] in prop_types else 0
sel_prop_type = st.sidebar.selectbox("Property Type", prop_types, index=type_default_idx)

carpet_sqft = st.sidebar.number_input("Carpet Area (sq.ft)", min_value=200, max_value=12000, value=int(p_defaults["carpet_sqft"]), step=50)

col_s1, col_s2 = st.sidebar.columns(2)
with col_s1:
    bhk = st.selectbox("BHK", [1, 2, 3, 4, 5, 0], index=[1, 2, 3, 4, 5, 0].index(p_defaults["bhk"]))
    floor = st.number_input("Floor", min_value=0, max_value=60, value=int(p_defaults["floor"]))
with col_s2:
    age_years = st.number_input("Building Age (Yrs)", min_value=0.0, max_value=50.0, value=float(p_defaults["age_years"]), step=0.5)
    total_floors = st.number_input("Total Floors", min_value=1, max_value=60, value=int(p_defaults["total_floors"]))

st.sidebar.markdown("---")
st.sidebar.header("🌐 Infrastructure & Legal Nuances")

road_width_ft = st.sidebar.slider("Road Access Width (Right of Way in ft)", 15, 100, int(p_defaults["road_width_ft"]), step=1)
dist_metro_km = st.sidebar.slider("Distance to Metro Transit (km)", 0.1, 14.0, float(p_defaults["dist_metro_km"]), step=0.1)
amenities_score = st.sidebar.slider("Amenities & Security Rating (1-10)", 1, 10, int(p_defaults["amenities_score"]))

col_s3, col_s4 = st.sidebar.columns(2)
with col_s3:
    rera_approved = st.selectbox("RERA Approval", ["Approved (Clear Title)", "Unapproved / Gram Panchayat"], index=0 if p_defaults["rera_approved"] == 1 else 1)
    rera_val = 1 if "Approved" in rera_approved else 0
with col_s4:
    flood_score = st.selectbox("Flood Risk Index", [1, 2, 3, 4, 5], index=[1, 2, 3, 4, 5].index(p_defaults["flood_hazard_score"]))

satellite_ndvi = st.sidebar.slider("Satellite NDVI Greenery Index", 0.05, 0.75, float(p_defaults["satellite_ndvi"]), step=0.01)

st.sidebar.markdown("---")
st.sidebar.header("Market Rate and Circular Rate")
st.sidebar.caption("Loadings are calculated on the Market Rate. The Circular Rate is a statutory reference and is never used as a silent Market Rate substitute.")
use_custom_market = st.sidebar.checkbox("Supply a Market Rate", value=False)
market_rate_sqft = None
if use_custom_market:
    market_rate_sqft = st.sidebar.number_input("Market Rate (₹ / sq.ft)", min_value=1.0, value=float(micro_markets[sel_mm]["base_sqft"]), step=100.0)
use_custom_circle = st.sidebar.checkbox("Override Circular Rate", value=False)
circle_rate_sqft = None
if use_custom_circle:
    circle_rate_sqft = st.sidebar.number_input("Circular Rate (₹ / sq.ft)", min_value=1.0, value=float(micro_markets[sel_mm]["circle_rate"]), step=100.0)

# Computation Engine
minfo = micro_markets[sel_mm]
lat, lon = minfo["lat"], minfo["lon"]
try:
    h3_idx = h3.geo_to_h3(lat, lon, 8) if hasattr(h3, 'geo_to_h3') else h3.latlng_to_cell(lat, lon, 8)
except Exception:
    h3_idx = "8860145a33fffff"

payload = {
    "city": sel_city,
    "micro_market": sel_mm,
    "property_type": sel_prop_type,
    "carpet_sqft": float(carpet_sqft),
    "bhk": int(bhk),
    "floor": int(floor),
    "total_floors": int(total_floors),
    "age_years": float(age_years),
    "road_width_ft": float(road_width_ft),
    "dist_metro_km": float(dist_metro_km),
    "amenities_score": int(amenities_score),
    "rera_approved": int(rera_val),
    "satellite_ndvi": float(satellite_ndvi),
    "satellite_density": float(p_defaults.get("satellite_density", 0.65)),
    "satellite_rooftop": int(p_defaults.get("satellite_rooftop", 4)),
    "flood_hazard_score": int(flood_score),
    "lat": lat,
    "lon": lon,
}
if market_rate_sqft:
    payload["market_rate_sqft"] = float(market_rate_sqft)
if circle_rate_sqft:
    payload["circle_rate_sqft"] = float(circle_rate_sqft)

if floor > total_floors:
    st.error("Floor cannot be greater than total floors.")
    st.stop()

try:
    result = engine.valuate(payload)
except Exception as exc:
    st.error(f"Valuation could not be completed: {exc}")
    st.stop()
valuation = result["valuation_output"]
pred_lakhs = valuation["fair_market_value_lakhs"]
rate_sqft = valuation["rate_per_sqft_inr"]
realizable_val_lakhs = valuation["realizable_value_lakhs"]
distressed_fsv_lakhs = valuation["forced_sale_value_lakhs"]
circle_val_lakhs = valuation["government_circle_value_lakhs"]
circle_rate_sqft = valuation["circular_rate_sqft"]
conf = result["conformal_confidence"]
conf_lower_lakhs = conf["lower_bound_lakhs"]
conf_upper_lakhs = conf["upper_bound_lakhs"]
conf_score = conf["confidence_score"]
risk_flags = result["lender_underwriting_decision"]["risk_flags"]
decision = result["lender_underwriting_decision"]

# Main Layout Tabs
tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Valuation & Credit Decision",
    "🔍 Loadings and explanation",
    "🛰️ Geospatial & Satellite Intelligence",
    "📈 Analytics & Model Benchmarks"
])

with tab1:
    col_v1, col_v2, col_v3, col_v4 = st.columns(4)
    with col_v1:
        st.metric("Loaded Market Valuation (FMV)", format_inr(pred_lakhs), f"₹{rate_sqft:,.0f} / sq.ft")
    with col_v2:
        st.metric("Realizable Value (90d)", format_inr(realizable_val_lakhs), "88% of FMV")
    with col_v3:
        st.metric("Forced Sale Value (FSV)", format_inr(distressed_fsv_lakhs), "72% Recovery Baseline")
    with col_v4:
        st.metric("Govt Circular Value", format_inr(circle_val_lakhs), f"₹{circle_rate_sqft:,.0f} / sq.ft, no loadings")

    st.caption(valuation["relationship"])
    if valuation["market_rate_fallback_used"]:
        st.warning(valuation["market_rate_note"])
    else:
        st.info(valuation["market_rate_note"])
    st.write(
        f"Lending value: {format_inr(valuation['lending_value_lakhs'])} "
        f"(equals Loaded Market Value). Circular Value is the statutory reference only."
    )
    if valuation["market_below_circular"]:
        st.error("market below circular rate: possible distressed locality or stale circular rate; refer for physical valuation")
    if valuation["market_far_above_circular"]:
        st.warning(
            f"market value is more than {valuation['gap_thresholds']['market_far_above_circular_ratio']}x circular value: "
            "review for possible overvaluation or under-declared registration"
        )
    st.write(
        f"Market Rate: ₹{valuation['market_rate_sqft']:,.0f}/sq.ft · "
        f"Unloaded market value: {format_inr(valuation['unloaded_market_value_lakhs'])} · "
        f"Loadings on Market Rate: {format_inr(valuation['total_loading_lakhs'])} · "
        f"ML cross-check: {format_inr(valuation['model_estimated_value_lakhs'])}"
    )
    st.write(
        f"If the same loadings were wrongly applied to the Circular Rate, the figure would be "
        f"{format_inr(valuation['incorrect_circular_loaded_value_lakhs'])}."
    )

    st.markdown("---")

    # Conformal Interval Display
    st.subheader("Model cross-check interval (prototype, synthetic calibration)")
    col_c1, col_c2 = st.columns([3, 1])
    with col_c1:
        st.info(
            f"**LightGBM cross-check interval:** **{format_inr(conf_lower_lakhs)}** to **{format_inr(conf_upper_lakhs)}** "
            f"around the model estimate **{format_inr(valuation['model_estimated_value_lakhs'])}** "
            f"(±{q_90_rel*100:.1f}%). This band is not the Loaded Market Value interval."
        )
    with col_c2:
        st.success(f"**File-quality score:** **{conf_score}/100**\n\n*Heuristic, not a calibrated probability. Synthetic-data conformal coverage was 90.94%.*")

    st.markdown("---")

    # Underwriting Decision Banner
    st.subheader("🏦 Hero Housing Finance Technical Underwriting Decision")
    decision_code = decision["decision_code"]
    if decision_code == "APPROVE_STP":
        st.markdown(f"""
        <div class="decision-box decision-green">
            <h3 style="margin: 0; color: #065F46;">GREEN CHANNEL: DESK REVIEW CANDIDATE</h3>
            <p style="margin: 6px 0 10px 0;">Decision support only. Physical valuation is not eliminated. Indicative prototype LTV 75%, subject to the prevailing RBI cap for the loan amount.</p>
            <b>Indicative LTV:</b> {decision['recommended_ltv_pct']}% | <b>Indicative max loan on FSV:</b> {format_inr(decision['max_eligible_loan_lakhs'])}
        </div>
        """, unsafe_allow_html=True)
    elif decision_code == "DESKTOP_REVIEW":
        st.markdown(f"""
        <div class="decision-box decision-amber">
            <h3 style="margin: 0; color: #92400E;">🟡 AMBER CHANNEL: DESKTOP HYBRID TECHNICAL REVIEW</h3>
            <p style="margin: 6px 0 10px 0;">{decision['action_desc']}</p>
            <b>Indicative LTV:</b> {decision['recommended_ltv_pct']}% | <b>Indicative max loan on FSV:</b> {format_inr(decision['max_eligible_loan_lakhs'])}
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="decision-box decision-red">
            <h3 style="margin: 0; color: #9F1239;">🔴 RED CHANNEL: PHYSICAL FIELD SURVEY TRIGGERED</h3>
            <p style="margin: 6px 0 10px 0;">{decision['action_desc']}</p>
            <b>Indicative LTV:</b> {decision['recommended_ltv_pct']}% | <b>Indicative max loan on FSV:</b> {format_inr(decision['max_eligible_loan_lakhs'])}
        </div>
        """, unsafe_allow_html=True)

    review_flags = decision.get("review_flags") or []
    if risk_flags:
        st.warning("⚠️ **Flagged Risk Conditions:**\n" + "\n".join([f"- {rf}" for rf in risk_flags]))
    if review_flags:
        st.warning("**Flagged for review:**\n" + "\n".join([f"- {rf}" for rf in review_flags]))
    if not risk_flags and not review_flags:
        st.success("✅ **Zero Risk Anomalies Detected** — Clean collateral profile.")

with tab2:
    st.subheader("Loadings calculated on Market Rate")
    st.write(result["loading_breakdown"]["schedule_note"])
    loading_df = pd.DataFrame([
        {
            "Loading": item["factor"],
            "Percent": f"{item['loading_pct'] * 100:.2f}%",
            "Amount on Market Rate (₹ Lakhs)": item["amount_lakhs"],
            "Calculated on": "Market Rate",
            "Detail": item["description"],
        }
        for item in result["loading_breakdown"]["loadings"]
    ])
    st.dataframe(loading_df, use_container_width=True)

    st.subheader("Explainable valuation waterfall")
    st.write("Each loading amount is loading % × Market Rate × area. Circular Rate is not the loading base.")

    shap_df = pd.DataFrame([
        {
            "Factor": item["factor"],
            "Impact (₹ Lakhs)": item["impact_lakhs"],
            "Description": item["description"],
        }
        for item in result["explainability_waterfall"]
    ])

    st.dataframe(shap_df, use_container_width=True)
    shap_chart_df = shap_df[shap_df["Factor"] != "Unloaded Market Rate Base"].copy()
    fig = px.bar(
        shap_chart_df, x="Impact (₹ Lakhs)", y="Factor", orientation="h",
        title="Loading amounts calculated on Market Rate",
        color="Impact (₹ Lakhs)", color_continuous_scale="RdYlGn"
    )
    fig.update_layout(height=400, yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.subheader("🛰️ Geospatial & Satellite Intelligence")
    col_g1, col_g2, col_g3 = st.columns(3)
    with col_g1:
        st.metric("Uber H3 Spatial Hex Index", str(h3_idx), "Res 8 Resolution (~0.7 km²)")
        st.metric("Right-of-Way Access Road", f"{road_width_ft} ft", "Adequate" if road_width_ft >= 25 else "Restricted Access")
    with col_g2:
        st.metric("Sentinel-2 NDVI Greenery", f"{satellite_ndvi:.2f}", "Lush Canopy" if satellite_ndvi > 0.35 else "Dense Urban")
        st.metric("Metro Transit Proximity", f"{dist_metro_km} km", "Walkable" if dist_metro_km <= 1.0 else "Feeder Required")
    with col_g3:
        st.metric("Flood Inundation Hazard", f"Zone {flood_score}/5", "Safe Zone" if flood_score <= 2 else "Inundation Risk")
        st.metric("Rooftop Structural Grade", f"Grade {payload['satellite_rooftop']} / 5", "Prototype input, not a live CV extract")

    st.markdown("---")
    st.subheader("📍 Interactive Micro-Market Map (H3 Spatial Context)")
    # Use free OpenStreetMap tiles (no API key required)
    m = folium.Map(location=[lat, lon], zoom_start=14, tiles="OpenStreetMap")
    folium.Marker(
        [lat, lon],
        popup=f"{sel_mm}<br>FMV: {format_inr(pred_lakhs)}",
        tooltip=sel_mm,
        icon=folium.Icon(color="red", icon="home", prefix="fa")
    ).add_to(m)
    # Approximate H3 hex boundary (simplified for demo)
    try:
        hex_boundary = h3.h3_to_geo_boundary(h3_idx) if hasattr(h3, 'h3_to_geo_boundary') else h3.cell_to_boundary(h3_idx)
        folium.Polygon(
            locations=hex_boundary,
            color="blue",
            weight=2,
            fill=True,
            fill_opacity=0.2,
            popup="H3 Res 8 Hex (~0.7 km²)"
        ).add_to(m)
    except Exception:
        pass
    st_folium(m, width=900, height=400)

with tab4:
    st.subheader("📈 Analytics & Quantitative Model Benchmarks")
    st.markdown("""
    The LightGBM cross-check was trained on **12,000 synthetic records**. The stored benchmark is a random holdout on that synthetic data, not a spatial block test and not a live-market result. A separate micro-market holdout retrain was weaker, so those figures are not shown as production accuracy.
    """)
    
    bench_data = {
        "Valuation Methodology": ["LightGBM cross-check on synthetic holdout", "Portal asking-price baseline on the same synthetic holdout", "Circular Rate x area on the same synthetic holdout"],
        "MdAPE (% Error)": [f"{benchmarks['HeroVal_AI']['MdAPE']}%", f"{benchmarks['Legacy_Portal_AVM']['MdAPE']}%", f"{benchmarks['Govt_Circle_Rate']['MdAPE']}%"],
        "P10 Precision (Within ±10%)": [f"{benchmarks['HeroVal_AI']['P10']}%", f"{benchmarks['Legacy_Portal_AVM']['P10']}%", f"{benchmarks['Govt_Circle_Rate']['P10']}%"],
        "P20 Precision (Within ±20%)": [f"{benchmarks['HeroVal_AI']['P20']}%", f"{benchmarks['Legacy_Portal_AVM']['P20']}%", f"{benchmarks['Govt_Circle_Rate']['P20']}%"],
        "R² Goodness of Fit": [benchmarks['HeroVal_AI']['R2'], benchmarks['Legacy_Portal_AVM']['R2'], benchmarks['Govt_Circle_Rate']['R2']]
    }
    st.table(pd.DataFrame(bench_data))

st.markdown("---")
st.caption("Hero Housing Fintech Challenge 2026 | Problem Statement 1: AI-Powered Digital Property Valuation Engine | Built for Hero Housing Finance Limited")
