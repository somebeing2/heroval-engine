"""Leak-free grouped training for the valuation cross-check.

Feature selection, tuning, and stacking use locality-grouped CV on the
development localities only. The grouped test localities are scored once.
"""

from __future__ import annotations

import json
import os

import joblib
import numpy as np
import optuna
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.neighbors import BallTree

ROOT = os.path.dirname(os.path.abspath(__file__))
OSM_DIR = os.path.join(ROOT, "data", "processed", "osm")
TIER1 = {
    "Mumbai", "Delhi", "Bangalore", "Chennai", "Kolkata", "Hyderabad", "Pune", "Ahmedabad",
}
OSM_KINDS = ["rail", "school", "hospital", "mall", "park", "lake", "highway"]


def mdape(y, pred) -> float:
    y = np.asarray(y, dtype=float)
    pred = np.maximum(np.asarray(pred, dtype=float), 1e-6)
    return float(np.median(np.abs(pred - y) / y) * 100)


def metric_block(y, pred) -> dict:
    y = np.asarray(y, dtype=float)
    pred = np.maximum(np.asarray(pred, dtype=float), 1e-6)
    ape = np.abs(pred - y) / y
    return {
        "MdAPE": round(float(np.median(ape) * 100), 2),
        "MAPE": round(float(np.mean(ape) * 100), 2),
        "P10": round(float(np.mean(ape <= 0.10) * 100), 2),
        "P20": round(float(np.mean(ape <= 0.20) * 100), 2),
    }


def load_listings() -> pd.DataFrame:
    path = os.path.join(ROOT, "data", "processed", "listings_adjusted.csv")
    df = pd.read_csv(path)
    raw = pd.read_csv(os.path.join(ROOT, "data", "raw", "india_house_price_challenge_train.csv"))
    raw = raw.drop_duplicates()
    raw["city"] = raw["ADDRESS"].astype(str).str.split(",").str[-1].str.strip()
    raw["locality"] = raw["ADDRESS"].astype(str).str.split(",").str[0].str.strip()
    raw["sqft"] = pd.to_numeric(raw["SQUARE_FT"], errors="coerce")
    raw["price_lakhs_raw"] = pd.to_numeric(raw["TARGET(PRICE_IN_LACS)"], errors="coerce")
    posted = raw[["city", "locality", "sqft", "price_lakhs_raw", "POSTED_BY"]].drop_duplicates()
    df = df.merge(posted, on=["city", "locality", "sqft", "price_lakhs_raw"], how="left")
    df["posted_by"] = df["POSTED_BY"].fillna("Unknown")
    df["group"] = df["city"].astype(str) + " | " + df["locality"].astype(str)
    df["log_sqft"] = np.log(df["sqft"])
    df["area_per_bhk"] = df["sqft"] / df["bhk"]
    df["city_tier"] = df["city"].isin(TIER1).astype(int)
    df["posted_dealer"] = (df["posted_by"] == "Dealer").astype(int)
    df["posted_builder"] = (df["posted_by"] == "Builder").astype(int)
    return df.reset_index(drop=True)


def load_osm_points(city: str, kind: str) -> np.ndarray:
    path = os.path.join(OSM_DIR, f"{city.replace(' ', '_')}__{kind}.json")
    if not os.path.exists(path):
        return np.empty((0, 2))
    points = json.load(open(path))
    if not points:
        return np.empty((0, 2))
    return np.radians([[p["lat"], p["lon"]] for p in points])


def attach_osm(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for kind in OSM_KINDS:
        out[f"dist_{kind}_km"] = np.nan
        out[f"count_{kind}_1km"] = np.nan
        out[f"count_{kind}_2km"] = np.nan
    out["dist_center_km"] = np.nan
    for city, index in out.groupby("city").groups.items():
        rows = out.loc[index]
        has_coord = rows["lat"].notna() & rows["lon"].notna()
        if has_coord.sum() == 0:
            continue
        coords = np.radians(rows.loc[has_coord, ["lat", "lon"]].to_numpy())
        center = np.radians([[rows.loc[has_coord, "lat"].median(), rows.loc[has_coord, "lon"].median()]])
        center_tree = BallTree(center, metric="haversine")
        dist_center, _ = center_tree.query(coords, k=1)
        out.loc[rows.loc[has_coord].index, "dist_center_km"] = dist_center[:, 0] * 6371
        for kind in OSM_KINDS:
            points = load_osm_points(city, kind)
            if len(points) == 0:
                continue
            tree = BallTree(points, metric="haversine")
            dist, _ = tree.query(coords, k=1)
            out.loc[rows.loc[has_coord].index, f"dist_{kind}_km"] = dist[:, 0] * 6371
            for radius, label in [(1.0, "1km"), (2.0, "2km")]:
                counts = tree.query_radius(coords, r=radius / 6371, count_only=True)
                out.loc[rows.loc[has_coord].index, f"count_{kind}_{label}"] = counts
    return out


BASE_FEATURES = [
    "sqft", "log_sqft", "bhk", "area_per_bhk", "rera", "ready_to_move",
    "under_construction", "resale", "posted_dealer", "posted_builder",
    "city_tier", "lat", "lon",
]
OSM_DISTANCE_FEATURES = [f"dist_{kind}_km" for kind in OSM_KINDS] + ["dist_center_km"]
OSM_DENSITY_FEATURES = [f"count_{kind}_{radius}" for kind in OSM_KINDS for radius in ("1km", "2km")]
KNN_FEATURES = ["knn_rate", "knn_distance_km", "knn_count"]


def knn_features(train: pd.DataFrame, other: pd.DataFrame, k: int = 15) -> pd.DataFrame:
    result = pd.DataFrame(index=other.index, columns=KNN_FEATURES, dtype=float)
    global_rate = float(train["rate_sqft"].median())
    for city, other_idx in other.groupby("city").groups.items():
        train_city = train[(train["city"] == city) & train["lat"].notna() & train["lon"].notna()]
        other_city = other.loc[other_idx]
        usable = other_city["lat"].notna() & other_city["lon"].notna()
        if len(train_city) < 3 or usable.sum() == 0:
            result.loc[other_idx, "knn_rate"] = float(train_city["rate_sqft"].median()) if len(train_city) else global_rate
            result.loc[other_idx, "knn_distance_km"] = np.nan
            result.loc[other_idx, "knn_count"] = 0
            continue
        tree = BallTree(np.radians(train_city[["lat", "lon"]].to_numpy()), metric="haversine")
        query = np.radians(other_city.loc[usable, ["lat", "lon"]].to_numpy())
        kk = min(k, len(train_city))
        dist, ind = tree.query(query, k=kk)
        rates = train_city["rate_sqft"].to_numpy()
        # Drop a zero-distance self match when the query row is also in the training city set.
        medians = []
        mean_dist = []
        counts = []
        train_ids = train_city.index.to_numpy()
        query_ids = other_city.loc[usable].index.to_numpy()
        for row_i, qid in enumerate(query_ids):
            neigh = ind[row_i]
            d = dist[row_i]
            keep = train_ids[neigh] != qid
            if keep.sum() == 0:
                keep = np.ones(len(neigh), dtype=bool)
            medians.append(float(np.median(rates[neigh][keep])))
            mean_dist.append(float(np.mean(d[keep]) * 6371))
            counts.append(int(keep.sum()))
        result.loc[query_ids, "knn_rate"] = medians
        result.loc[query_ids, "knn_distance_km"] = mean_dist
        result.loc[query_ids, "knn_count"] = counts
        missing = other_city.index[~usable]
        result.loc[missing, "knn_rate"] = float(train_city["rate_sqft"].median())
        result.loc[missing, "knn_count"] = 0
    result["knn_rate"] = result["knn_rate"].fillna(global_rate)
    result["knn_count"] = result["knn_count"].fillna(0)
    return result


def design_matrix(train: pd.DataFrame, other: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    frame = other.copy()
    if any(col in features for col in KNN_FEATURES):
        knn = knn_features(train, other)
        for col in KNN_FEATURES:
            frame[col] = knn[col]
    matrix = frame.reindex(columns=features).apply(pd.to_numeric, errors="coerce")
    return matrix.fillna(matrix.median(numeric_only=True)).fillna(0)


def grouped_cv_score(df: pd.DataFrame, features: list[str], model_factory, folds: int = 4) -> dict:
    groups = df["group"]
    splitter = GroupKFold(n_splits=folds)
    scores = []
    train_scores = []
    for train_idx, valid_idx in splitter.split(df, groups=groups):
        train = df.iloc[train_idx]
        valid = df.iloc[valid_idx]
        model = model_factory()
        x_train = design_matrix(train, train, features)
        x_valid = design_matrix(train, valid, features)
        model.fit(x_train, train["price_lakhs"])
        scores.append(mdape(valid["price_lakhs"], model.predict(x_valid)))
        train_scores.append(mdape(train["price_lakhs"], model.predict(x_train)))
    return {
        "cv_mdape": round(float(np.mean(scores)), 2),
        "cv_mdape_std": round(float(np.std(scores)), 2),
        "train_mdape": round(float(np.mean(train_scores)), 2),
    }


def baseline_cv(df: pd.DataFrame) -> float:
    groups = df["group"]
    splitter = GroupKFold(n_splits=4)
    scores = []
    for train_idx, valid_idx in splitter.split(df, groups=groups):
        train = df.iloc[train_idx]
        valid = df.iloc[valid_idx]
        city_rate = train.groupby("city")["rate_sqft"].median()
        locality_rate = train.groupby(["city", "locality"])["rate_sqft"].median()
        pred = []
        for row in valid.itertuples(index=False):
            rate = locality_rate.get((row.city, row.locality), city_rate.get(row.city, train["rate_sqft"].median()))
            pred.append(rate * row.sqft / 100000)
        scores.append(mdape(valid["price_lakhs"], pred))
    return round(float(np.mean(scores)), 2)


def make_lgbm(params=None):
    import lightgbm as lgb
    params = params or {}
    return lgb.LGBMRegressor(
        n_estimators=int(params.get("n_estimators", 250)),
        learning_rate=float(params.get("learning_rate", 0.05)),
        num_leaves=int(params.get("num_leaves", 31)),
        min_child_samples=int(params.get("min_child_samples", 20)),
        random_state=42,
        verbose=-1,
        monotone_constraints=None,
    )


def tune_model(df, features, kind: str, trials: int = 12) -> dict:
    def objective(trial):
        if kind == "lightgbm":
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 150, 400),
                "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.12),
                "num_leaves": trial.suggest_int("num_leaves", 16, 64),
                "min_child_samples": trial.suggest_int("min_child_samples", 10, 40),
            }
            factory = lambda: make_lgbm(params)
        elif kind == "xgboost":
            from xgboost import XGBRegressor
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 150, 400),
                "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.12),
                "max_depth": trial.suggest_int("max_depth", 3, 8),
                "min_child_weight": trial.suggest_float("min_child_weight", 1, 8),
            }
            factory = lambda: XGBRegressor(
                **params, random_state=42, n_jobs=-1, verbosity=0,
                monotone_constraints="(1" + ",0" * (len(features) - 1) + ")",
            )
        elif kind == "catboost":
            from catboost import CatBoostRegressor
            params = {
                "iterations": trial.suggest_int("iterations", 150, 400),
                "learning_rate": trial.suggest_float("learning_rate", 0.03, 0.12),
                "depth": trial.suggest_int("depth", 4, 8),
            }
            factory = lambda: CatBoostRegressor(**params, random_seed=42, verbose=False)
        elif kind == "random_forest":
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 120, 280),
                "min_samples_leaf": trial.suggest_int("min_samples_leaf", 2, 12),
                "max_features": trial.suggest_float("max_features", 0.4, 1.0),
            }
            factory = lambda: RandomForestRegressor(**params, random_state=42, n_jobs=-1)
        else:
            params = {
                "n_estimators": trial.suggest_int("n_estimators", 120, 280),
                "min_samples_leaf": trial.suggest_int("min_samples_leaf", 2, 12),
                "max_features": trial.suggest_float("max_features", 0.4, 1.0),
            }
            factory = lambda: ExtraTreesRegressor(**params, random_state=42, n_jobs=-1)
        return grouped_cv_score(df, features, factory, folds=3)["cv_mdape"]

    study = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=42))
    study.optimize(objective, n_trials=trials, show_progress_bar=False)
    return {"best_cv_mdape": study.best_value, "params": study.best_params}


def fit_named(kind, params, features):
    if kind == "lightgbm":
        model = make_lgbm(params)
        # Price should not fall when listed area rises, other inputs held fixed.
        mono = [1 if name == "sqft" else 0 for name in features]
        model.set_params(monotone_constraints=mono)
        return model
    if kind == "xgboost":
        from xgboost import XGBRegressor
        mono = "(1" + ",0" * (len(features) - 1) + ")"
        return XGBRegressor(**params, random_state=42, n_jobs=-1, verbosity=0, monotone_constraints=mono)
    if kind == "catboost":
        from catboost import CatBoostRegressor
        return CatBoostRegressor(**params, random_seed=42, verbose=False)
    if kind == "random_forest":
        return RandomForestRegressor(**params, random_state=42, n_jobs=-1)
    return ExtraTreesRegressor(**params, random_state=42, n_jobs=-1)


def oof_predictions(df, features, fitted_specs):
    groups = df["group"]
    splitter = GroupKFold(n_splits=4)
    oof = {name: np.zeros(len(df)) for name in fitted_specs}
    for train_idx, valid_idx in splitter.split(df, groups=groups):
        train = df.iloc[train_idx]
        valid = df.iloc[valid_idx]
        x_train = design_matrix(train, train, features)
        x_valid = design_matrix(train, valid, features)
        for name, (kind, params) in fitted_specs.items():
            model = fit_named(kind, params, features)
            model.fit(x_train, train["price_lakhs"])
            oof[name][valid_idx] = model.predict(x_valid)
    return oof


def main():
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    df = attach_osm(load_listings())
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=7)
    dev_idx, test_idx = next(splitter.split(df, groups=df["group"]))
    dev = df.iloc[dev_idx].reset_index(drop=True)
    test = df.iloc[test_idx].reset_index(drop=True)

    experiments = []
    current = list(BASE_FEATURES)
    base_score = grouped_cv_score(dev, current, make_lgbm)
    experiments.append({"step": "base", "features": len(current), **base_score, "kept": True})

    for name, family in [
        ("osm_distance", OSM_DISTANCE_FEATURES),
        ("osm_density", OSM_DENSITY_FEATURES),
        ("knn_comparables", KNN_FEATURES),
    ]:
        trial_features = current + family
        score = grouped_cv_score(dev, trial_features, make_lgbm)
        kept = score["cv_mdape"] < experiments[-1]["cv_mdape"]
        experiments.append({"step": name, "features": len(trial_features), **score, "kept": kept})
        if kept:
            current = trial_features

    baseline = baseline_cv(dev)
    tuned = {}
    for kind in ["random_forest", "extra_trees", "lightgbm", "xgboost", "catboost"]:
        tuned[kind] = tune_model(dev, current, kind, trials=8)
        print(kind, tuned[kind])

    specs = {kind: (kind, tuned[kind]["params"]) for kind in tuned}
    oof = oof_predictions(dev, current, specs)
    oof_frame = pd.DataFrame(oof)
    ridge = Ridge(alpha=1.0, positive=True)
    ridge.fit(oof_frame, dev["price_lakhs"])
    stack_oof = ridge.predict(oof_frame)
    blend_oof = oof_frame.mean(axis=1)
    stack_cv = mdape(dev["price_lakhs"], stack_oof)
    blend_cv = mdape(dev["price_lakhs"], blend_oof)
    best_single = min(tuned, key=lambda name: tuned[name]["best_cv_mdape"])

    # Final untouched grouped test, scored once.
    fitted = {}
    test_preds = {}
    x_dev = design_matrix(dev, dev, current)
    x_test = design_matrix(dev, test, current)
    for kind, params in ((k, tuned[k]["params"]) for k in tuned):
        model = fit_named(kind, params, current)
        model.fit(x_dev, dev["price_lakhs"])
        fitted[kind] = model
        test_preds[kind] = model.predict(x_test)

    test_matrix = pd.DataFrame(test_preds)
    stack_test = ridge.predict(test_matrix[list(oof_frame.columns)])
    blend_test = test_matrix.mean(axis=1).to_numpy()

    city_rate = dev.groupby("city")["rate_sqft"].median()
    locality_rate = dev.groupby(["city", "locality"])["rate_sqft"].median()
    baseline_test = []
    for row in test.itertuples(index=False):
        rate = locality_rate.get((row.city, row.locality), city_rate.get(row.city, dev["rate_sqft"].median()))
        baseline_test.append(rate * row.sqft / 100000)

    # Grouped split-conformal on development localities, evaluated once on the test localities.
    calib_split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=11)
    fit_idx, cal_idx = next(calib_split.split(dev, groups=dev["group"]))
    fit_part, cal_part = dev.iloc[fit_idx], dev.iloc[cal_idx]
    chosen = best_single
    chosen_model = fit_named(chosen, tuned[chosen]["params"], current)
    chosen_model.fit(design_matrix(fit_part, fit_part, current), fit_part["price_lakhs"])
    cal_pred = chosen_model.predict(design_matrix(fit_part, cal_part, current))
    cal_rel = np.abs(cal_pred - cal_part["price_lakhs"].to_numpy()) / np.maximum(cal_pred, 1e-6)
    q90 = float(np.quantile(cal_rel, 0.90))
    test_pred = test_preds[chosen]
    lower = test_pred * (1 - q90)
    upper = test_pred * (1 + q90)
    coverage = float(np.mean((test["price_lakhs"] >= lower) & (test["price_lakhs"] <= upper)) * 100)
    width = float(np.mean(upper - lower))

    # Wider band when comparable support is thin.
    test_knn = knn_features(dev, test)
    sparse = test_knn["knn_count"].fillna(0).to_numpy() < 8
    q_sparse = float(np.quantile(cal_rel, 0.95))
    lower2 = np.where(sparse, test_pred * (1 - q_sparse), lower)
    upper2 = np.where(sparse, test_pred * (1 + q_sparse), upper)
    coverage2 = float(np.mean((test["price_lakhs"].to_numpy() >= lower2) & (test["price_lakhs"].to_numpy() <= upper2)) * 100)
    width2 = float(np.mean(upper2 - lower2))

    report = {
        "development_rows": int(len(dev)),
        "test_rows": int(len(test)),
        "development_localities": int(dev["group"].nunique()),
        "test_localities": int(test["group"].nunique()),
        "selected_features": current,
        "ablation": experiments,
        "baseline_grouped_cv_mdape": baseline,
        "tuned": tuned,
        "stack_oof_mdape": round(stack_cv, 2),
        "blend_oof_mdape": round(blend_cv, 2),
        "stack_weights": {name: round(float(weight), 4) for name, weight in zip(oof_frame.columns, ridge.coef_)},
        "best_single": best_single,
        "final_test": {
            "baseline": metric_block(test["price_lakhs"], baseline_test),
            **{kind: metric_block(test["price_lakhs"], pred) for kind, pred in test_preds.items()},
            "ridge_stack": metric_block(test["price_lakhs"], stack_test),
            "simple_blend": metric_block(test["price_lakhs"], blend_test),
        },
        "intervals": {
            "q90": round(q90, 4),
            "coverage_pct": round(coverage, 2),
            "mean_width_lakhs": round(width, 2),
            "sparse_q95_coverage_pct": round(coverage2, 2),
            "sparse_mean_width_lakhs": round(width2, 2),
        },
    }
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    with open(os.path.join(ROOT, "models", "grouped_benchmark.json"), "w") as handle:
        json.dump(report, handle, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
