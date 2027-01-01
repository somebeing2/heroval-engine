# HeroVal-AI: Digital Property Valuation & Underwriting Risk Engine

[![Live Demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688.svg)](https://fastapi.tiangolo.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Status:** Decision-support prototype on real listing data from about 2018–2020, index-adjusted with the RBI House Price Index to Q2 FY2026-27. Listing prices are not registered deed prices. Loadings are a lender policy schedule. The random-forest cross-check scored 22.90% MdAPE on an untouched locality-grouped test. The reported collateral value remains the loaded Market Rate. It does not replace an empanelled valuer.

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

**HeroVal-AI** is a collateral decision-support prototype. The reported Fair Market Value is the Loaded Market Value. A LightGBM model is retained only as a cross-check. Physical valuation is reduced only where the file is clean; it is not eliminated.

### Valuation and loading (jury clarification)

The reported Fair Market Value is a **loaded Market Rate valuation**:

`Loaded Market Value = Market Rate × area × (1 + sum of property loadings)`

Each loading rupee amount is `loading % × Market Rate × area`. The percentages are a lender policy schedule, to be calibrated with Hero Housing valuation data. They are not estimated from the listing files and are not an official circular. The Market Rate is the locality median of HPI-adjusted listing prices per sq.ft when that locality has at least 10 cleaned listings; otherwise the city median is used and flagged.

The reported Fair Market Value and the lending / collateral value are both the Loaded Market Value. They are never raised to the Circular Value.

The **Circular Rate** (circle rate / guidance value / ready reckoner) is kept as a statutory / stamp-duty reference: `Circular Value = Circular Rate × area`. Property loadings are **not** applied to the Circular Rate.

Gap flags, with configurable thresholds:
- If Loaded Market Value / Circular Value is below `market_below_circular_ratio` (default `1.0`): `market below circular rate: possible distressed locality or stale circular rate; refer for physical valuation`.
- If that ratio is above `market_far_above_circular_ratio` (default `1.5`): flag for review, because a large gap can signal overvaluation or under-declared registration.

If no Market Rate is supplied, the prototype uses the synthetic micro-market baseline already stored in this repository and **flags** that fallback. It never silently reuses the Circular Rate as the Market Rate. Real Market Rate figures should come from registered IGRS deeds, deflated portal comparables, or empanelled valuer surveys. The micro-market baselines in this prototype are synthetic and are labelled as such.

The loading percentages are the prototype schedule already used in this codebase. They are not an official government loading circular. Confirm the expected schedule in the organisers' clarification session.

### Performance (synthetic data, held-out evaluation)

These figures are from a random holdout on 12,000 **synthetic** records. They are not live-market results and are not a comparison with Hero Housing's empanelled valuers.

| Check on synthetic holdout | MdAPE | MAPE | P10 |
| :--- | :---: | :---: | :---: |
| LightGBM cross-check | 4.61% | 5.93% | 83.28% |
| Loaded Market Rate formula | 3.63% | 4.42% | 92.39% |
| Circular Rate × area | 39.88% | — | 1.56% |

The loaded formula scores well here because the synthetic target was generated from a similar schedule. That does not establish accuracy on real transactions.

A separate retrain that held out four micro-markets produced MdAPE 7.70% and conformal coverage 70.4% on those unseen synthetic markets. The stored model was not replaced, because the headline value is the loading formula and the spatial retrain was weaker.

The conformal band applies to the LightGBM cross-check, not to the Loaded Market Value.

---

## Full-Spectrum Analytics

This is a complete analytics project spanning the value chain:

- **Descriptive**: H3 spatial distributions, micro-market medians, Market Rate vs Circular Rate disparity.
- **Diagnostic**: Asking-price inflation (10-18%), cash-to-cheque spreads, spatial autocorrelation.
- **Predictive**: LightGBM cross-check on synthetic features, with a prototype conformal band.
- **Prescriptive**: Green / Amber / Red routing for credit review. Green means a desk-review candidate, not automatic sanction and not a waiver of valuation policy.

Limitations: synthetic rates, prototype loading percentages, heuristic file-quality score, no live deed or satellite ingestion, and no substitute for title, legal, or physical inspection.

---

## Quickstart & Deployment

```bash
git clone https://github.com/somebeing2/heroval-engine.git
cd heroval-engine
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

**Live demo URL** (updates only after the deployed branch is changed or merged): [https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/)

Streamlit Community Cloud should use `streamlit_app.py` and `requirements.txt`. This branch also adds `runtime.txt` (`python-3.12`). Merging to `main` updates the live app only if that app is configured to deploy from `main`. Until then, point the app at `cursor/market-rate-loading-5430` and `streamlit_app.py`.

---

## Regulatory Fit

The prototype shows collateral value, indicative LTV, and flags for valuer referral. Indicative LTVs are prototype caps, not a statement of the current RBI or NHB limit for a given loan. Realizable-value and forced-sale haircuts are prototype assumptions. No protected personal attributes are used.
