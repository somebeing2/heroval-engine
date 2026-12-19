# 🏠 HeroVal-AI: Digital Property Valuation & Underwriting Risk Engine

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://streamlit.io/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

> **Hackathon submission for the Hero Housing Fintech Challenge (Problem Statement 1: AI-Powered Digital Property Valuation Engine for India)**

**Enhanced prototype**: Interactive Folium map + H3 hex, Plotly SHAP-style waterfall, and stricter spatial group cross-validation.

---

## 📌 Executive Overview

Collateral valuation remains one of the slowest and most expensive bottlenecks in Indian housing finance (3–7 days, ₹1,500–3,500 per file, ±18–25% inter-valuer variance).

**HeroVal-AI** is a multi-modal geospatial AVM that fuses IGRS deeds, circle rates, RERA, Sentinel-2 NDVI/NDBI, OSM road graphs, flood hazard, and portal listings (with asking-price deflation). It produces explainable valuations with **Inductive Conformal Prediction** 90% bounds suitable for NHB/RBI audit.

### Performance (synthetic data, spatial group split by micro-market)

| Metric | Legacy Portal AVM | Circle Rate | **HeroVal-AI** |
| :--- | :---: | :---: | :---: |
| MdAPE | ~14% | ~39% | **~8.6%** |
| P10 (≤ ±10%) | ~0% | ~2% | **~55%** |
| P20 (≤ ±20%) | 100% | ~7% | **~72%** |
| Latency | 24–48 hrs | N/A | **<100 ms** |
| Confidence | None | None | **90% Conformal** |

*Note: Earlier random-split numbers (~4.6% MdAPE) were optimistic due to spatial leakage. Spatial GroupShuffleSplit by micro-market is the more rigorous evaluation and still beats baselines substantially.*

---

## 🧠 Full-Spectrum Analytics

This is a complete analytics project spanning the value chain:

- **Descriptive**: H3 spatial distributions, micro-market medians, circle-rate disparity.
- **Diagnostic**: Asking-price inflation (10–18%), cash-to-cheque spreads, spatial autocorrelation.
- **Predictive**: LightGBM on 20+ engineered features + hierarchical spatial comps + conformal prediction.
- **Prescriptive**: Green / Amber / Red tri-track routing with dynamic LTV and inspection waiver logic.

Feature importance (spatial model): carpet area, H3 comps, circle rate, age, metro distance, road width, NDVI dominate — consistent with Indian real-estate economics.

---

## ⚡ Quickstart & Deployment

```bash
git clone https://github.com/somebeing2/heroval-engine.git
cd heroval-engine
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

**Streamlit Community Cloud**: Connect the repo at share.streamlit.io, main file `streamlit_app.py`. The enhanced version includes an interactive map and Plotly charts (requires the updated requirements.txt).

---

## Regulatory Fit

NHB LTV / Forced Sale Value guidelines, Fair Practices Code (no protected attributes), full audit trail with conformal intervals and factor attributions.
