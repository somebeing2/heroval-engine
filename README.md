# HeroVal

Decision support for Hero Housing Finance collateral review. The live demo is [heroval-engine on Streamlit](https://heroval-engine-jqniybq36tnkvsnyc9ceev.streamlit.app/).

The reported collateral value is the loaded locality Market Rate. A random forest is shown only as a cross-check. The tool does not replace an empanelled valuer and does not sanction a loan.

The Streamlit demo lists the data sources, a step-by-step breakdown of the collateral value, and a TreeSHAP explanation of the random-forest cross-check. That explanation does not explain the collateral value, which is the loaded Market Rate formula.

## How the valuation works

1. Market Rate is the median listing price per sq.ft in the locality, after an RBI House Price Index adjustment, when that locality has at least 10 cleaned listings. Otherwise the city median is used and flagged.
2. Loadings are a lender policy schedule, to be calibrated with Hero Housing valuation data. They are not estimated from the listing files and they are not an official circular.
3. Loaded Market Value = Market Rate × area × (1 + sum of loadings).
4. Collateral value equals that Loaded Market Value. It is never raised to the Circular Value.
5. Circular Rate is entered by the user. If the loaded value is below the Circular Value, the file is referred for physical valuation. If it is more than 1.5 times the Circular Value, the file is flagged for review.

## Data

| Source | Rows | Licence | Role |
| :--- | ---: | :--- | :--- |
| [House Price Prediction Challenge](https://www.kaggle.com/datasets/anmolkumar/house-price-prediction-challenge) | 29,451 raw | GPL-2 | Main listing file, about 2020 |
| [Bengaluru House Price Data](https://www.kaggle.com/datasets/amitabhajoy/bengaluru-house-price-data) | 13,320 | CC0 | Bengaluru listings, mostly 2018 |
| RBI House Price Index | quarterly | RBI published series | Adjustment to Q2 FY2026-27 |

These are listing or asking prices, not registered sale-deed prices. A production version would use registered deeds and Hero Housing's own valuation history. Source notes are in [data/SOURCE.md](data/SOURCE.md).

## Results

Untouched locality-grouped test of HPI-adjusted listing prices. Lower MdAPE and MAPE are better.

| Method | MdAPE | MAPE | Within 10% | Within 20% |
| :--- | ---: | ---: | ---: | ---: |
| Locality or city median × area | 25.84% | 34.87% | 21.51% | 39.91% |
| Random forest cross-check | 22.90% | 36.52% | 25.20% | 45.30% |

The forest is better on median error and worse on average error, so it is not used as the collateral value. The calibrated range covered 84.12% of those held-out listing prices. It is not a 90% guarantee on unseen localities.

Locality spellings were merged with a reviewed map in `data/processed/locality_canonical_map.csv`. The dropdown shows canonical localities with at least 10 listings. That cleanup did not change the grouped-test model metrics, because the cross-check does not use locality names.

## Limitations

- Listing prices, not deeds.
- Listing month is assumed for the index adjustment.
- No floor, age, or title fields in the training files. Those loadings are policy defaults.
- Circular Rate is not filled from an official table.
- OpenStreetMap features were tested and not kept in the final cross-check.

## Run locally

```bash
git clone https://github.com/somebeing2/heroval-engine.git
cd heroval-engine
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

FastAPI, optional:

```bash
uvicorn app.main:app --reload
```

Streamlit Community Cloud should use `streamlit_app.py`, `requirements.txt`, and `runtime.txt` (`python-3.12`). The live app updates from `main` only if it is configured to deploy from `main`. After a merge, reboot the app in Streamlit Cloud if it does not refresh.

## Repository

| Path | Contents |
| :--- | :--- |
| `streamlit_app.py` | Credit-panel demo |
| `app/` | Valuation engine and FastAPI app |
| `models/grouped_rf.pkl` | Random forest cross-check |
| `data/` | Listing files, HPI series, locality rates |
| `experiments/` | Feature-search outputs, OSM cache, unused earlier model |
| `tests/` | Engine, API, and Streamlit smoke tests |

## Docs

- [Market Rate loadings](docs/MARKET_RATE_LOADING.md)
- [Feature research](docs/FEATURE_RESEARCH.md)
- [Feature experiments](docs/FEATURE_EXPERIMENTS.md)
- [Model benchmark](docs/MODEL_BENCHMARK.md)
- [Advanced methods](docs/ADVANCED_METHODS.md)
- [Submission note](docs/HeroVal_AI_Fintech_Challenge_Submission.md)

## Licence

The repository includes an MIT licence file. Listing datasets keep their own licences, recorded above.
