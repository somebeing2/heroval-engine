# Feature experiments

All scores below are locality-grouped cross-validation on the development localities only. The same four folds were used for every experiment. The grouped test localities were not used for feature selection, tuning, or stacking.

Model for the feature grid: LightGBM with fixed settings. Metric: MdAPE, mean and standard deviation across folds.

## Feature families

| Family | Features |
| :--- | :--- |
| Base attributes | `sqft`, `bhk`, `rera`, `ready_to_move`, `under_construction`, `resale` |
| Derived ratios | `log_sqft`, `area_per_bhk` |
| Listing-type flags | `posted_dealer`, `posted_builder` |
| Location | `lat`, `lon`, `city_tier` |
| Locality encoding | training-fold locality median rate, with city fallback |
| OSM distances | distance to rail, school, hospital, mall, park, lake, highway, and city listing centre |
| OSM densities | counts of those amenities within 1 km and 2 km |
| Spatial kNN | median rate of 15 nearest training listings, mean neighbour distance, neighbour count |

OpenStreetMap extracts were cached for 12 cities. Other cities have missing OSM values, filled inside the model matrix. Coordinates are missing for the Bengaluru-only file, so those rows do not get OSM or kNN distances.

## Each family on top of the base set

| Experiment | CV MdAPE mean | CV std | Train-val gap |
| :--- | ---: | ---: | ---: |
| Base only | 39.132 | 3.445 | 0.923 |
| Base + derived | 39.013 | 3.596 | — |
| Base + listing flags | 36.472 | 3.548 | — |
| Base + location | 23.243 | 0.110 | — |
| Base + locality encoding | 23.718 | 0.469 | — |
| Base + OSM distance | 38.264 | 8.214 | — |
| Base + OSM density | 38.324 | 5.866 | — |
| Base + kNN | 22.333 | 0.893 | — |

kNN and location are the families that change generalisation. OSM alone barely helps, partly because coverage is incomplete.

## Combinations

The full grid is in `experiments/feature_experiments.csv` (180 logged rows, including forward and backward steps).

Best mean: `base+derived+location+osm_distance+knn`, MdAPE 21.813, std 0.552.

One-standard-error rule: 0.276. The simplest set within that band is `base+location+knn`, MdAPE 22.058, std 0.537. That is the selected family set.

Forward stepwise ended at base + kNN + location + listing flags + OSM density. Backward elimination kept almost everything. Both scored close to the best mean, but they keep families the one-standard-error rule does not need.

## What did not help

- Derived ratios alone: 39.013 versus base 39.132.
- OSM distance or density alone: about 38.3, with high fold variance.
- Locality encoding plus kNN: about 23.1, worse than kNN alone at 22.333. The two families are redundant. On unseen localities the locality encoding falls back to the city median, while kNN can still use nearby training listings.
- Adding OSM on top of location and kNN improved the best mean by only about 0.2 point, inside one standard error.

## Permutation check

On `base+location+knn`, grouped permutation importance kept `sqft`, `knn_rate`, `bhk`, `city_tier`, `lon`, `lat`, `knn_distance_km`, and `rera`. It dropped `ready_to_move`, `knn_count`, `resale`, and `under_construction` because shuffling them did not stably worsen validation MdAPE. The reduced set scored 21.875, slightly better than 22.058.

## Final feature set

`sqft`, `knn_rate`, `bhk`, `city_tier`, `lon`, `lat`, `knn_distance_km`, `rera`.

The reported collateral value remains the loaded locality Market Rate. The random forest beat the city-fallback baseline on grouped-test MdAPE (22.90% versus 25.84%) but not on MAPE (36.52% versus 34.87%), so the collateral rule was not switched.
