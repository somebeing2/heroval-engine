# Advanced methods

This round reuses the PR #3 locality split, four grouped folds, and selected features:

`sqft`, `knn_rate`, `bhk`, `city_tier`, `lon`, `lat`, `knn_distance_km`, `rera`.

PR #3 published random-forest grouped-test MdAPE 22.90 and MAPE 36.52. Rerunning the same split and parameters here gives MdAPE 22.63 and MAPE 36.71. The table below uses this rerun, so every method is scored on the same code path. The published PR #3 figures remain the review baseline for that pull request.

AutoGluon 1.6.4 requires scikit-learn below 1.10. Its run used scikit-learn 1.9.1. The random forest was then rechecked on scikit-learn 1.10 and scored the same 21.12 / 22.63.

TabPFN installed, but model weights could not be downloaded. The package requires a Prior Labs license token, which is not available in this environment. No TabPFN score is reported.

## Comparison

Grouped CV MdAPE is the out-of-fold score on development localities. The final test is the untouched grouped locality holdout, scored once per finalist. Interval coverage uses out-of-fold residual quantiles and is measured on that final test.

| Method | Grouped CV MdAPE | Test MdAPE | Test MAPE | Within 10% | Within 20% | Coverage | Mean width, ₹ lakhs | Train MdAPE | Runtime |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Random forest | 21.12 | 22.63 | 36.71 | 25.38 | 45.46 | 86.17% | 147.06 | 12.09 | 26 s |
| Spatial residual kNN | 24.95 | 25.55 | 41.06 | 22.84 | 41.08 | 90.59% | 197.59 | — | 2 s |
| MLP | 20.84 | 23.40 | 36.73 | 22.60 | 43.89 | 87.91% | 154.81 | 17.84 | 25 s |
| AutoGluon best quality | 20.91 | 22.53 | 32.94 | 24.68 | 45.25 | 91.05% | 157.15 | — | 1010 s |
| Caruana blend | 20.40 | 22.29 | 34.82 | 25.04 | 46.05 | 88.05% | 146.70 | — | included above |
| TabPFN | — | — | — | — | — | — | — | — | not run |

AutoGluon's fold-0 leaderboard was led by `WeightedEnsemble_L3`, then `WeightedEnsemble_L2`. FastAI was skipped because it was not installed. Bagging used locality fold ids, so a locality stayed inside one bagging fold.

The Caruana blend selected MLP, AutoGluon, and random forest.

## Recommendation

Keep the random forest as the cross-check.

- AutoGluon improved grouped-CV MdAPE by 0.21 point, not the 1 point required for adoption. Its test MAPE was better, but the CV margin is too small, and a three-level ensemble is harder to defend to a credit panel than one forest.
- The Caruana blend improved grouped-CV MdAPE by 0.72 point, still short of 1 point.
- The MLP improved grouped-CV MdAPE by 0.28 point and was worse on the final test.
- Spatial residual correction made both CV and test scores worse. Neighbouring residuals from other localities did not transfer cleanly to unseen localities.

The reported collateral value stays the loaded locality Market Rate. None of these methods is a reason to replace that rule.
