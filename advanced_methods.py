"""Advanced methods on the PR #3 locality split and selected features.

Development/test split: GroupShuffleSplit, test_size=0.20, random_state=7.
Grouped CV: GroupKFold, 4 folds, same as PR #3.
"""

from __future__ import annotations

import json
import os
import time
import traceback

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.neighbors import BallTree
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler

from feature_experiments import matrix
from train_grouped import attach_osm, fit_named, load_listings, mdape, metric_block

ROOT = os.path.dirname(os.path.abspath(__file__))
FEATURES = ["sqft", "knn_rate", "bhk", "city_tier", "lon", "lat", "knn_distance_km", "rera"]
RF_PARAMS = {"n_estimators": 216, "min_samples_leaf": 3, "max_features": 0.49359671220172163}


def grouped_fold_ids(frame, n_splits=4):
    ids = np.zeros(len(frame), dtype=int)
    splitter = GroupKFold(n_splits=n_splits)
    for fold, (_, valid_idx) in enumerate(splitter.split(frame, groups=frame["group"])):
        ids[valid_idx] = fold
    return ids


def load_split():
    df = attach_osm(load_listings())
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=7)
    dev_idx, test_idx = next(splitter.split(df, groups=df["group"]))
    dev = df.iloc[dev_idx].reset_index(drop=True)
    test = df.iloc[test_idx].reset_index(drop=True)
    folds = list(GroupKFold(n_splits=4).split(dev, groups=dev["group"]))
    return dev, test, folds


def interval_from_oof(y, pred, test_y, test_pred, q=0.90):
    rel = np.abs(pred - y) / np.maximum(pred, 1e-6)
    qq = float(np.quantile(rel, q))
    lower, upper = test_pred * (1 - qq), test_pred * (1 + qq)
    coverage = float(np.mean((test_y >= lower) & (test_y <= upper)) * 100)
    width = float(np.mean(upper - lower))
    return {"q": round(qq, 4), "coverage_pct": round(coverage, 2), "mean_width_lakhs": round(width, 2)}


def rf_oof(dev, folds):
    oof = np.zeros(len(dev))
    train_scores = []
    for train_idx, valid_idx in folds:
        train, valid = dev.iloc[train_idx], dev.iloc[valid_idx]
        model = fit_named("random_forest", RF_PARAMS, FEATURES)
        model.fit(matrix(train, train, FEATURES), train["price_lakhs"])
        oof[valid_idx] = model.predict(matrix(train, valid, FEATURES))
        train_scores.append(mdape(train["price_lakhs"], model.predict(matrix(train, train, FEATURES))))
    return oof, float(np.mean(train_scores))


def spatial_residual_oof(dev, folds, base_oof):
    """kNN residual smoothing using only out-of-fold residuals from training localities."""
    corrected = base_oof.copy()
    residual = dev["price_lakhs"].to_numpy() - base_oof
    for train_idx, valid_idx in folds:
        train = dev.iloc[train_idx]
        valid = dev.iloc[valid_idx]
        usable_train = train["lat"].notna() & train["lon"].notna()
        usable_valid = valid["lat"].notna() & valid["lon"].notna()
        if usable_train.sum() < 5 or usable_valid.sum() == 0:
            continue
        tree = BallTree(np.radians(train.loc[usable_train, ["lat", "lon"]]), metric="haversine")
        query = np.radians(valid.loc[usable_valid, ["lat", "lon"]])
        dist, ind = tree.query(query, k=min(15, int(usable_train.sum())))
        train_resid = residual[train_idx][usable_train.to_numpy()]
        smooth = []
        for row_dist, row_ind in zip(dist, ind):
            weights = 1.0 / np.maximum(row_dist, 1e-4)
            smooth.append(float(np.sum(weights * train_resid[row_ind]) / np.sum(weights)))
        valid_positions = np.flatnonzero(usable_valid.to_numpy())
        corrected[valid_idx[valid_positions]] = base_oof[valid_idx[valid_positions]] + np.array(smooth)
    return corrected


def mlp_oof(dev, folds):
    oof = np.zeros(len(dev))
    train_scores = []
    for train_idx, valid_idx in folds:
        train, valid = dev.iloc[train_idx], dev.iloc[valid_idx]
        x_train = matrix(train, train, FEATURES)
        x_valid = matrix(train, valid, FEATURES)
        scaler = StandardScaler()
        xt = scaler.fit_transform(x_train)
        xv = scaler.transform(x_valid)
        model = MLPRegressor(
            hidden_layer_sizes=(64, 32),
            alpha=1e-3,
            learning_rate_init=1e-3,
            max_iter=200,
            early_stopping=True,
            random_state=42,
        )
        y = np.log1p(train["price_lakhs"].to_numpy())
        model.fit(xt, y)
        oof[valid_idx] = np.expm1(model.predict(xv))
        train_scores.append(mdape(train["price_lakhs"], np.expm1(model.predict(xt))))
    return oof, float(np.mean(train_scores))


def caruana(oof_map, y, rounds=20):
    names = list(oof_map)
    chosen = []
    best = None
    for _ in range(rounds):
        scores = []
        for name in names:
            trial = chosen + [name]
            pred = np.mean([oof_map[n] for n in trial], axis=0)
            scores.append((mdape(y, pred), name))
        scores.sort()
        if best is not None and scores[0][0] >= best - 1e-9:
            break
        best = scores[0][0]
        chosen.append(scores[0][1])
    return chosen, best


def try_autogluon(dev, test, folds):
    from autogluon.tabular import TabularPredictor

    started = time.time()
    oof = np.zeros(len(dev))
    leaderboard = None
    for fold, (train_idx, valid_idx) in enumerate(folds):
        train = dev.iloc[train_idx]
        valid = dev.iloc[valid_idx]
        train_frame = matrix(train, train, FEATURES).copy()
        train_frame["price_lakhs"] = train["price_lakhs"].to_numpy()
        train_frame["group"] = grouped_fold_ids(train)
        path = os.path.join(ROOT, "models", "autogluon", f"fold{fold}")
        predictor = TabularPredictor(
            label="price_lakhs",
            path=path,
            problem_type="regression",
            eval_metric="mean_absolute_percentage_error",
            groups="group",
        )
        predictor.fit(train_frame, presets="best_quality", time_limit=180, num_bag_folds=4, num_stack_levels=1, verbosity=0)
        valid_frame = matrix(train, valid, FEATURES)
        oof[valid_idx] = predictor.predict(valid_frame).to_numpy()
        if leaderboard is None:
            leaderboard = predictor.leaderboard(silent=True).head(8).to_dict(orient="records")
    # Final test model trained on all development rows, scored once.
    full = matrix(dev, dev, FEATURES).copy()
    full["price_lakhs"] = dev["price_lakhs"].to_numpy()
    full["group"] = grouped_fold_ids(dev)
    predictor = TabularPredictor(
        label="price_lakhs",
        path=os.path.join(ROOT, "models", "autogluon", "full"),
        problem_type="regression",
        eval_metric="mean_absolute_percentage_error",
        groups="group",
    )
    predictor.fit(full, presets="best_quality", time_limit=240, num_bag_folds=4, num_stack_levels=1, verbosity=0)
    test_pred = predictor.predict(matrix(dev, test, FEATURES)).to_numpy()
    return {
        "oof": oof,
        "test_pred": test_pred,
        "leaderboard": leaderboard or predictor.leaderboard(silent=True).head(8).to_dict(orient="records"),
        "runtime_sec": round(time.time() - started, 1),
    }


def try_tabpfn(dev, test, folds):
    from tabpfn import TabPFNRegressor

    started = time.time()
    oof = np.zeros(len(dev))
    rng = np.random.default_rng(42)
    for train_idx, valid_idx in folds:
        train, valid = dev.iloc[train_idx], dev.iloc[valid_idx]
        # TabPFN has a practical row limit. Use a locality-respecting subsample.
        if len(train) > 3000:
            groups = train["group"].drop_duplicates()
            keep_groups = set(rng.choice(groups.to_numpy(), size=min(len(groups), 400), replace=False))
            sample = train[train["group"].isin(keep_groups)]
            if len(sample) > 3000:
                sample = sample.sample(3000, random_state=42)
        else:
            sample = train
        model = TabPFNRegressor(device="cpu")
        model.fit(matrix(sample, sample, FEATURES).to_numpy(), sample["price_lakhs"].to_numpy())
        oof[valid_idx] = model.predict(matrix(train, valid, FEATURES).to_numpy())
    groups = dev["group"].drop_duplicates()
    keep_groups = set(rng.choice(groups.to_numpy(), size=min(len(groups), 400), replace=False))
    sample = dev[dev["group"].isin(keep_groups)]
    if len(sample) > 3000:
        sample = sample.sample(3000, random_state=42)
    model = TabPFNRegressor(device="cpu")
    model.fit(matrix(sample, sample, FEATURES).to_numpy(), sample["price_lakhs"].to_numpy())
    test_pred = model.predict(matrix(dev, test, FEATURES).to_numpy())
    return {"oof": oof, "test_pred": test_pred, "runtime_sec": round(time.time() - started, 1), "train_rows": int(len(sample))}


def main():
    started = time.time()
    dev, test, folds = load_split()
    y = dev["price_lakhs"].to_numpy()
    test_y = test["price_lakhs"].to_numpy()
    results = {}

    t0 = time.time()
    rf_pred_oof, rf_train = rf_oof(dev, folds)
    rf_model = fit_named("random_forest", RF_PARAMS, FEATURES)
    rf_model.fit(matrix(dev, dev, FEATURES), dev["price_lakhs"])
    rf_test = rf_model.predict(matrix(dev, test, FEATURES))
    results["random_forest"] = {
        "cv_mdape": round(mdape(y, rf_pred_oof), 2),
        "train_mdape": round(rf_train, 2),
        "test": metric_block(test_y, rf_test),
        "interval": interval_from_oof(y, rf_pred_oof, test_y, rf_test),
        "runtime_sec": round(time.time() - t0, 1),
    }
    print("rf", results["random_forest"], flush=True)

    t0 = time.time()
    spatial_oof = spatial_residual_oof(dev, folds, rf_pred_oof)
    # Final spatial correction: residuals from development OOF, applied to test using development coordinates.
    test_spatial = rf_test.copy()
    usable = dev["lat"].notna() & dev["lon"].notna()
    test_usable = test["lat"].notna() & test["lon"].notna()
    if usable.sum() >= 5 and test_usable.sum():
        tree = BallTree(np.radians(dev.loc[usable, ["lat", "lon"]]), metric="haversine")
        dist, ind = tree.query(np.radians(test.loc[test_usable, ["lat", "lon"]]), k=15)
        resid = (dev["price_lakhs"].to_numpy() - rf_pred_oof)[usable.to_numpy()]
        smooth = []
        for row_dist, row_ind in zip(dist, ind):
            weights = 1.0 / np.maximum(row_dist, 1e-4)
            smooth.append(float(np.sum(weights * resid[row_ind]) / np.sum(weights)))
        test_spatial[np.flatnonzero(test_usable.to_numpy())] = rf_test[np.flatnonzero(test_usable.to_numpy())] + np.array(smooth)
    results["spatial_residual_knn"] = {
        "cv_mdape": round(mdape(y, spatial_oof), 2),
        "train_mdape": None,
        "test": metric_block(test_y, test_spatial),
        "interval": interval_from_oof(y, spatial_oof, test_y, test_spatial),
        "runtime_sec": round(time.time() - t0, 1),
    }
    print("spatial", results["spatial_residual_knn"], flush=True)

    t0 = time.time()
    mlp_pred_oof, mlp_train = mlp_oof(dev, folds)
    # one final MLP on all development rows
    scaler = StandardScaler()
    x_dev = scaler.fit_transform(matrix(dev, dev, FEATURES))
    mlp = MLPRegressor(hidden_layer_sizes=(64, 32), alpha=1e-3, max_iter=200, early_stopping=True, random_state=42)
    mlp.fit(x_dev, np.log1p(dev["price_lakhs"]))
    mlp_test = np.expm1(mlp.predict(scaler.transform(matrix(dev, test, FEATURES))))
    results["mlp"] = {
        "cv_mdape": round(mdape(y, mlp_pred_oof), 2),
        "train_mdape": round(mlp_train, 2),
        "test": metric_block(test_y, mlp_test),
        "interval": interval_from_oof(y, mlp_pred_oof, test_y, mlp_test),
        "runtime_sec": round(time.time() - t0, 1),
    }
    print("mlp", results["mlp"], flush=True)

    oof_map = {"random_forest": rf_pred_oof, "spatial": spatial_oof, "mlp": mlp_pred_oof}
    test_map = {"random_forest": rf_test, "spatial": test_spatial, "mlp": mlp_test}

    try:
        ag = try_autogluon(dev, test, folds)
        results["autogluon"] = {
            "cv_mdape": round(mdape(y, ag["oof"]), 2),
            "train_mdape": None,
            "test": metric_block(test_y, ag["test_pred"]),
            "interval": interval_from_oof(y, ag["oof"], test_y, ag["test_pred"]),
            "runtime_sec": ag["runtime_sec"],
            "leaderboard": ag["leaderboard"],
        }
        oof_map["autogluon"] = ag["oof"]
        test_map["autogluon"] = ag["test_pred"]
        print("autogluon", results["autogluon"]["cv_mdape"], results["autogluon"]["test"], flush=True)
    except Exception as exc:
        results["autogluon"] = {"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-800:]}
        print("autogluon failed", results["autogluon"]["error"], flush=True)

    try:
        tp = try_tabpfn(dev, test, folds)
        results["tabpfn"] = {
            "cv_mdape": round(mdape(y, tp["oof"]), 2),
            "train_mdape": None,
            "test": metric_block(test_y, tp["test_pred"]),
            "interval": interval_from_oof(y, tp["oof"], test_y, tp["test_pred"]),
            "runtime_sec": tp["runtime_sec"],
            "train_rows": tp["train_rows"],
        }
        oof_map["tabpfn"] = tp["oof"]
        test_map["tabpfn"] = tp["test_pred"]
        print("tabpfn", results["tabpfn"]["cv_mdape"], results["tabpfn"]["test"], flush=True)
    except Exception as exc:
        results["tabpfn"] = {"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-800:]}
        print("tabpfn failed", results["tabpfn"]["error"], flush=True)

    chosen, blend_cv = caruana(oof_map, y)
    blend_oof = np.mean([oof_map[name] for name in chosen], axis=0)
    blend_test = np.mean([test_map[name] for name in chosen], axis=0)
    results["caruana"] = {
        "members": chosen,
        "cv_mdape": round(float(blend_cv), 2),
        "test": metric_block(test_y, blend_test),
        "interval": interval_from_oof(y, blend_oof, test_y, blend_test),
    }
    print("caruana", results["caruana"], flush=True)

    results["split"] = {
        "dev_rows": int(len(dev)),
        "test_rows": int(len(test)),
        "features": FEATURES,
        "runtime_sec": round(time.time() - started, 1),
    }
    with open(os.path.join(ROOT, "models", "advanced_methods.json"), "w") as handle:
        json.dump(results, handle, indent=2, default=str)


if __name__ == "__main__":
    main()
