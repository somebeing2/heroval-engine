# Model benchmark

## Grouped improvement round

Feature selection and tuning used locality-grouped cross-validation on development localities only. The grouped test was scored once.

| Model | Grouped CV MdAPE | Final grouped-test MdAPE | Final grouped-test MAPE |
| :--- | ---: | ---: | ---: |
| Locality/city median baseline | — | 25.84 | 34.87 |
| Random forest | 21.01 | 22.90 | 36.52 |
| Extra Trees | 21.46 | 23.36 | 37.43 |
| XGBoost | 21.77 | 23.34 | 36.85 |
| LightGBM | 21.84 | 24.00 | 38.33 |
| CatBoost | 21.85 | 23.74 | 37.43 |
| Ridge stack | 20.90 out of fold | 22.71 | 36.49 |
| Simple blend | 21.08 out of fold | 22.70 | 36.60 |

The stack beat the best single model by 0.11 MdAPE point on grouped CV, below the 0.5 point adoption margin. The random forest is the cross-check.

Nominal 90% split-conformal intervals, calibrated on held-out development localities, covered 84.12% of the grouped test. Mean width was ₹138.07 lakhs. The previous grouped Extra Trees band covered 78.90%.

Train MdAPE on the selected feature set was 17.37%, against validation MdAPE 22.06%. The gap is the generalisation cost of unseen localities.

## Earlier benchmark


Evaluation uses listing prices adjusted with the RBI House Price Index to Q2 FY2026-27. These are not registered deed prices.

Locality median rates used as features were computed inside each training fold only. The locality-grouped holdout keeps every listing from a held-out locality out of training.

| Split | Method | MdAPE | MAPE | Within 10% | Within 20% | 90% band coverage |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Random | Locality median × area | 16.09% | 23.95% | 34.53% | 58.02% | — |
| Random | Random Forest | 14.25% | 22.27% | 37.97% | 63.02% | 90.26% |
| Random | Extra Trees | 14.28% | 22.19% | 38.27% | 62.69% | 90.06% |
| Random | LightGBM | 15.54% | 23.21% | 35.14% | 59.71% | 90.23% |
| Random | XGBoost | 15.14% | 23.02% | 35.86% | 60.07% | 89.81% |
| Random | CatBoost | 15.68% | 23.67% | 34.35% | 59.08% | 90.04% |
| Random | Ridge stack | 14.67% | 22.75% | 36.90% | 62.20% | 90.37% |
| Random | Simple blend | 14.81% | 22.62% | 36.74% | 61.28% | 90.13% |
| Locality grouped | Locality median × area | 23.99% | 32.07% | 22.74% | 42.66% | — |
| Locality grouped | Random Forest | 22.21% | 30.49% | 24.31% | 45.64% | 80.18% |
| Locality grouped | Extra Trees | 21.94% | 30.43% | 24.73% | 46.41% | 78.90% |
| Locality grouped | LightGBM | 22.47% | 30.79% | 24.11% | 45.61% | 79.70% |
| Locality grouped | XGBoost | 21.93% | 30.40% | 23.95% | 46.42% | 79.96% |
| Locality grouped | CatBoost | 22.30% | 30.95% | 23.84% | 45.64% | 79.60% |
| Locality grouped | Ridge stack | 23.69% | 33.14% | 23.01% | 43.10% | 78.48% |
| Locality grouped | Simple blend | 22.00% | 30.42% | 24.47% | 46.29% | 79.39% |

## Chosen cross-check

Extra Trees. XGBoost had the lowest locality-grouped MdAPE at 21.93%, and Extra Trees was 21.94%. That gap is not meaningful, so the simpler scikit-learn model is the cross-check. The reported collateral value remains the loaded locality Market Rate, not the model output.

Grouped coverage is about 79–80%, below the 90% calibration target. The band is wider in unfamiliar localities and should not be described as a 90% guarantee there.

## Limitations

- Listing / asking prices, not registered sale deeds.
- Listing month is assumed: calendar Q2 2020 for the all-India file, and calendar 2018 for the Bengaluru file. Many Bengaluru rows have no date.
- RBI HPI is city-wide and deed-based. It does not capture locality mix, and Q2 FY2026-27 values are provisional.
- Cities outside the old 10-city index use the all-India index and are flagged.
- The two listing files use different area definitions. Bengaluru `total_sqft` is often super built-up area.
- No floor, age, amenity, parking, or view fields are available to estimate loadings. Loadings are a lender policy schedule.
- Circular Rate is user-supplied. No open Bengaluru guidance-value table was used.

## Improvement directions

Data: registered deeds, Hero Housing valuer history, floor/age/amenity features, and OpenStreetMap geo features.

Methods: spatial features and kNN comparables, quantile or conformal intervals checked on grouped holdouts, a hedonic plus gradient-boosting hybrid, monotonic constraints, and drift monitoring with recalibration.
