"""Family-level feature experiments with locality-grouped CV.

Every experiment uses the same folds. The grouped test localities are not
used here. Results are written to models/feature_experiments.csv.
"""

from __future__ import annotations

import itertools
import json
import os

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

from train_grouped import (
    BASE_FEATURES,
    KNN_FEATURES,
    OSM_DENSITY_FEATURES,
    OSM_DISTANCE_FEATURES,
    attach_osm,
    design_matrix,
    knn_features,
    load_listings,
    make_lgbm,
    mdape,
)

ROOT = os.path.dirname(os.path.abspath(__file__))

FAMILIES = {
    "base": ["sqft", "bhk", "rera", "ready_to_move", "under_construction", "resale"],
    "derived": ["log_sqft", "area_per_bhk"],
    "listing_flags": ["posted_dealer", "posted_builder"],
    "location": ["lat", "lon", "city_tier"],
    "locality_encoding": ["locality_rate"],
    "osm_distance": OSM_DISTANCE_FEATURES,
    "osm_density": OSM_DENSITY_FEATURES,
    "knn": KNN_FEATURES,
}
OPTIONAL = [name for name in FAMILIES if name != "base"]


def add_locality_rate(train: pd.DataFrame, frame: pd.DataFrame) -> pd.Series:
    locality = train.groupby(["city", "locality"])["rate_sqft"].median()
    city = train.groupby("city")["rate_sqft"].median()
    global_rate = float(train["rate_sqft"].median())
    values = []
    for row in frame.itertuples(index=False):
        values.append(locality.get((row.city, row.locality), city.get(row.city, global_rate)))
    return pd.Series(values, index=frame.index)


def matrix(train, other, features):
    frame = other.copy()
    if "locality_rate" in features:
        frame["locality_rate"] = add_locality_rate(train, other)
    # design_matrix fills knn columns when requested and ignores unknown extras.
    built = design_matrix(train, frame, [f for f in features if f != "locality_rate"])
    if "locality_rate" in features:
        built["locality_rate"] = frame["locality_rate"].to_numpy()
    return built.reindex(columns=features)


def features_for(families):
    cols = []
    for name in ["base", *families]:
        cols.extend(FAMILIES[name])
    return cols


def score_features(dev, features, folds):
    fold_scores = []
    train_scores = []
    for train_idx, valid_idx in folds:
        train = dev.iloc[train_idx]
        valid = dev.iloc[valid_idx]
        model = make_lgbm()
        x_train = matrix(train, train, features)
        x_valid = matrix(train, valid, features)
        model.fit(x_train, train["price_lakhs"])
        fold_scores.append(mdape(valid["price_lakhs"], model.predict(x_valid)))
        train_scores.append(mdape(train["price_lakhs"], model.predict(x_train)))
    mean = float(np.mean(fold_scores))
    std = float(np.std(fold_scores, ddof=1))
    return {
        "cv_mdape_mean": round(mean, 3),
        "cv_mdape_std": round(std, 3),
        "train_mdape_mean": round(float(np.mean(train_scores)), 3),
        "train_val_gap": round(mean - float(np.mean(train_scores)), 3),
        "fold_scores": [round(s, 3) for s in fold_scores],
    }


def main():
    df = attach_osm(load_listings())
    # Same development split used later for the untouched test. Test rows are dropped here.
    from sklearn.model_selection import GroupShuffleSplit
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=7)
    dev_idx, _ = next(splitter.split(df, groups=df["group"]))
    dev = df.iloc[dev_idx].reset_index(drop=True)
    folds = list(GroupKFold(n_splits=4).split(dev, groups=dev["group"]))

    rows = []
    cache = {}

    def record(exp_id, families, note):
        key = tuple(families)
        if key not in cache:
            cache[key] = score_features(dev, features_for(families), folds)
            print(exp_id, families, cache[key]["cv_mdape_mean"], flush=True)
        score = cache[key]
        rows.append({
            "id": exp_id,
            "families": "+".join(["base", *families]),
            "n_features": len(features_for(families)),
            "model": "lightgbm_fixed",
            "note": note,
            **{k: score[k] for k in ("cv_mdape_mean", "cv_mdape_std", "train_mdape_mean", "train_val_gap")},
            "fold_scores": json.dumps(score["fold_scores"]),
        })
        return score

    record("base", [], "base attributes only")
    for family in OPTIONAL:
        record(f"alone_{family}", [family], "family alone on top of base")

    # Exhaustive subsets of optional families. Forward, backward, and pair checks are read from this grid.
    for size in range(1, len(OPTIONAL) + 1):
        for combo in itertools.combinations(OPTIONAL, size):
            record("combo_" + "+".join(combo), list(combo), "exhaustive family subset")

    grid = pd.DataFrame(rows).drop_duplicates(subset=["families"])
    # Forward stepwise
    chosen = []
    current = record("forward_0", [], "forward stepwise start")["cv_mdape_mean"]
    remaining = list(OPTIONAL)
    step = 0
    while remaining:
        scored = []
        for family in remaining:
            scored.append((record(f"forward_try_{family}", chosen + [family], "forward candidate")["cv_mdape_mean"], family))
        scored.sort()
        best_score, best_family = scored[0]
        if best_score < current - 1e-9:
            chosen.append(best_family)
            remaining.remove(best_family)
            current = best_score
            step += 1
            record(f"forward_{step}", list(chosen), "forward accepted")
        else:
            break

    # Backward elimination from all optional families
    kept = list(OPTIONAL)
    current = record("backward_start", kept, "backward start")["cv_mdape_mean"]
    changed = True
    step = 0
    while changed and kept:
        changed = False
        trials = []
        for family in kept:
            trial = [name for name in kept if name != family]
            trials.append((record(f"backward_drop_{family}", trial, "backward candidate")["cv_mdape_mean"], family, trial))
        trials.sort()
        if trials[0][0] <= current + 1e-9:
            kept = trials[0][2]
            current = trials[0][0]
            step += 1
            record(f"backward_{step}", list(kept), "backward accepted drop")
            changed = True

    out = pd.DataFrame(rows).drop_duplicates(subset=["id", "families"])
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    out.to_csv(os.path.join(ROOT, "models", "feature_experiments.csv"), index=False)

    combo = out[out["note"] == "exhaustive family subset"].copy()
    best = combo.sort_values(["cv_mdape_mean", "n_features"]).iloc[0]
    se = float(best["cv_mdape_std"]) / np.sqrt(4)
    eligible = combo[combo["cv_mdape_mean"] <= float(best["cv_mdape_mean"]) + se]
    winner = eligible.sort_values(["n_features", "cv_mdape_mean"]).iloc[0]
    summary = {
        "best_mean_families": best["families"],
        "best_mean": float(best["cv_mdape_mean"]),
        "best_std": float(best["cv_mdape_std"]),
        "one_se": round(float(se), 3),
        "selected_families": winner["families"],
        "selected_mean": float(winner["cv_mdape_mean"]),
        "selected_std": float(winner["cv_mdape_std"]),
        "forward_families": ["base", *chosen],
        "backward_families": ["base", *kept],
    }
    with open(os.path.join(ROOT, "models", "feature_selection.json"), "w") as handle:
        json.dump(summary, handle, indent=2)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
