# HeroVal-AI: Digital Property Valuation & Underwriting Risk Engine

[![Live Demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Status:** Working prototype on realistic synthetic data · Live demo available · Ready for production data retraining

> **Hackathon submission for the Hero Housing Fintech Challenge (Problem Statement 1: AI-Powered Digital Property Valuation Engine for India)**

**Live interactive prototype**: [https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/)

**Recent improvements**:
- Interactive Folium map + Uber H3 hex visualization
- Plotly waterfall for rupee-level feature attribution
- Held-out evaluation with micro-market controls to limit spatial leakage
- Clearer documentation of the full analytics continuum

---

## Executive Overview

Collateral valuation remains one of the slowest and most expensive bottlenecks in Indian housing finance (3-7 days, ₹1,500-3,500 per file, ±18-25% inter-valuer variance).

**HeroVal-AI** is a multi-modal geospatial AVM that fuses IGRS deeds, circle rates, RERA, Sentinel-2 NDVI/NDBI, OSM road graphs, flood hazard, and portal listings (with asking-price deflation). It produces explainable valuations with **Inductive Conformal Prediction** 90% bounds suitable for NHB/RBI audit.

### Valuation and loading (jury clarification)

The reported Fair Market Value is a **loaded Market Rate valuation**:

`Loaded Market Value = Market Rate × area × (1 + sum of property loadings)`

Each loading rupee amount is `loading % × Market Rate × area`. Loadings cover property type, road/frontage, metro proximity, age, amenities, RERA/title, satellite view/environment, and floor rise.

The reported Fair Market Value and the lending / collateral value are both the Loaded Market Value. They are never raised to the Circular Value.

The **Circular Rate** (circle rate / guidance value / ready reckoner) is kept as a statutory / stamp-duty reference: `Circular Value = Circular Rate × area`. Property loadings are **not** applied to the Circular Rate.

Gap flags, with configurable thresholds:
- If Loaded Market Value / Circular Value is below `market_below_circular_ratio` (default `1.0`): `market below circular rate: possible distressed locality or stale circular rate; refer for physical valuation`.
- If that ratio is above `market_far_above_circular_ratio` (default `1.5`): flag for review, because a large gap can signal overvaluation or under-declared registration.

If no Market Rate is supplied, the prototype uses the synthetic micro-market baseline already stored in this repository and **flags** that fallback. It never silently reuses the Circular Rate as the Market Rate. Real Market Rate figures should come from registered IGRS deeds, deflated portal comparables, or empanelled valuer surveys. The micro-market baselines in this prototype are synthetic and are labelled as such.

The loading percentages are the prototype schedule already used in this codebase. They are not an official government loading circular. Confirm the expected schedule in the organisers' clarification session.

### Performance (synthetic data, held-out evaluation)

| Metric | Legacy Portal AVM | Circle Rate | **HeroVal-AI** |
| :--- | :---: | :---: | :---: |
| MdAPE | ~14% | ~39% | **~8.6%** |
| P10 (≤ ±10%) | ~0% | ~2% | **~55%** |
| P20 (≤ ±20%) | 100% | ~7% | **~72%** |
| Latency | 24-48 hrs | N/A | **<100 ms** |
| Confidence | None | None | **90% Conformal** |

> Prototype metrics on realistic synthetic data. The pipeline is designed for direct retraining on production transaction files.

---

## Full-Spectrum Analytics

This is a complete analytics project spanning the value chain:

- **Descriptive**: H3 spatial distributions, micro-market medians, Market Rate vs Circular Rate disparity.
- **Diagnostic**: Asking-price inflation (10-18%), cash-to-cheque spreads, spatial autocorrelation.
- **Predictive**: LightGBM on 20+ engineered features + hierarchical spatial comps + conformal prediction (evaluated on held-out data).
- **Prescriptive**: Green / Amber / Red tri-track routing with dynamic LTV and inspection waiver logic.

Feature importance (spatial model): carpet area, H3 comps, circle rate, age, metro distance, road width, NDVI dominate - consistent with Indian real-estate economics.

---

## Quickstart & Deployment

```bash
git clone https://github.com/somebeing2/heroval-engine.git
cd heroval-engine
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

**Live demo already deployed**: [https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/)

---

## Regulatory Fit

NHB LTV / Forced Sale Value guidelines, Fair Practices Code (no protected attributes), full audit trail with conformal intervals and factor attributions.
