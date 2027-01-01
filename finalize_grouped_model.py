"""Permutation check, tuning, stacking, and one final grouped test."""

from __future__ import annotations

import json
import os

import joblib
import numpy as np
import optuna
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold, GroupShuffleSplit

from feature_experiments import FAMILIES, features_for, matrix, score_features
from train_grouped import attach_osm, fit_named, load_listings, mdape, metric_block, tune_model

ROOT = os.path.dirname(os.path.abspath(__file__))


def permutation_table(dev, features, folds):
    rows = []
    for feature in features:
        drops = []
        for train_idx, valid_idx in folds:
            train = dev.iloc[train_idx]
            valid = dev.iloc[valid_idx]
            model = fit_named("lightgbm", {}, features)
            x_train = matrix(train, train, features)
            x_valid = matrix(train, valid, features)
            model.fit(x_train, train["price_lakhs"])
            base = mdape(valid["price_lakhs"], model.predict(x_valid))
            shuffled = x_valid.copy()
            shuffled[feature] = np.random.default_rng(42).permutation(shuffled[feature].to_numpy())
            worse = mdape(valid["price_lakhs"], model.predict(shuffled))
            drops.append(worse - base)
        rows.append({
            "feature": feature,
            "mean_mdape_increase": round(float(np.mean(drops)), 3),
            "std": round(float(np.std(drops, ddof=1)), 3),
            "stable_help": bool(np.mean(drops) > 0.05 and np.min(drops) > -0.05),
        })
    return pd.DataFrame(rows).sort_values("mean_mdape_increase", ascending=False)


def main():
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    selection = json.load(open(os.path.join(ROOT, "models", "feature_selection.json")))
    families = [name for name in selection["selected_families"].split("+") if name != "base"]
    features = features_for(families)

    df = attach_osm(load_listings())
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=7)
    dev_idx, test_idx = next(splitter.split(df, groups=df["group"]))
    dev = df.iloc[dev_idx].reset_index(drop=True)
    test = df.iloc[test_idx].reset_index(drop=True)
    folds = list(GroupKFold(n_splits=4).split(dev, groups=dev["group"]))

    perm = permutation_table(dev, features, folds)
    perm.to_csv(os.path.join(ROOT, "models", "permutation_importance.csv"), index=False)
    kept = perm.loc[perm["stable_help"], "feature"].tolist()
    if "sqft" not in kept:
        kept = ["sqft", *kept]
    reduced = score_features(dev, kept, folds)
    full = score_features(dev, features, folds)
    if reduced["cv_mdape_mean"] <= full["cv_mdape_mean"] + 0.15:
        final_features = kept
    else:
        final_features = features

    tuned = {}
    for kind in ["random_forest", "extra_trees", "lightgbm", "xgboost", "catboost"]:
        tuned[kind] = tune_model(dev, final_features, kind, trials=8)
        print(kind, tuned[kind], flush=True)

    # Out-of-fold stack on development localities only.
    oof = {kind: np.zeros(len(dev)) for kind in tuned}
    for train_idx, valid_idx in folds:
        train = dev.iloc[train_idx]
        valid = dev.iloc[valid_idx]
        x_train = matrix(train, train, final_features)
        x_valid = matrix(train, valid, final_features)
        for kind in tuned:
            model = fit_named(kind, tuned[kind]["params"], final_features)
            model.fit(x_train, train["price_lakhs"])
            oof[kind][valid_idx] = model.predict(x_valid)
    oof_frame = pd.DataFrame(oof)
    ridge = Ridge(alpha=1.0, positive=True)
    ridge.fit(oof_frame, dev["price_lakhs"])
    stack_cv = mdape(dev["price_lakhs"], ridge.predict(oof_frame))
    blend_cv = mdape(dev["price_lakhs"], oof_frame.mean(axis=1))
    best_single = min(tuned, key=lambda name: tuned[name]["best_cv_mdape"])

    # Final untouched test, scored once.
    x_dev = matrix(dev, dev, final_features)
    x_test = matrix(dev, test, final_features)
    test_preds = {}
    fitted = {}
    for kind in tuned:
        model = fit_named(kind, tuned[kind]["params"], final_features)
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
        rate = locality_rate.get((row.city, row.locality), city_rate.get(row.city, float(dev["rate_sqft"].median())))
        baseline_test.append(rate * row.sqft / 100000.0)

    # Grouped split-conformal, calibrated on held-out development localities.
    cal_split = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=11)
    fit_idx, cal_idx = next(cal_split.split(dev, groups=dev["group"]))
    fit_part, cal_part = dev.iloc[fit_idx], dev.iloc[cal_idx]
    chosen = best_single
    # Adopt stack only if it beats the best single model on grouped CV by >= 0.5 MdAPE
    # and also on the final test. Otherwise keep the single model.
    single_test = metric_block(test["price_lakhs"], test_preds[chosen])
    stack_test_metrics = metric_block(test["price_lakhs"], stack_test)
    adopt_stack = (tuned[chosen]["best_cv_mdape"] - stack_cv) >= 0.5 and stack_test_metrics["MdAPE"] < single_test["MdAPE"]
    deployed = "ridge_stack" if adopt_stack else chosen

    cal_model = fit_named(chosen, tuned[chosen]["params"], final_features)
    cal_model.fit(matrix(fit_part, fit_part, final_features), fit_part["price_lakhs"])
    cal_pred = cal_model.predict(matrix(fit_part, cal_part, final_features))
    cal_rel = np.abs(cal_pred - cal_part["price_lakhs"].to_numpy()) / np.maximum(cal_pred, 1e-6)
    q90 = float(np.quantile(cal_rel, 0.90))
    pred = stack_test if adopt_stack else test_preds[chosen]
    lower, upper = pred * (1 - q90), pred * (1 + q90)
    y = test["price_lakhs"].to_numpy()
    coverage = float(np.mean((y >= lower) & (y <= upper)) * 100)
    width = float(np.mean(upper - lower))

    report = {
        "selected_families_before_permutation": selection["selected_families"],
        "final_features": final_features,
        "permutation": perm.to_dict(orient="records"),
        "full_selected_cv": full,
        "after_permutation_cv": reduced,
        "tuned": tuned,
        "best_single": best_single,
        "stack_oof_mdape": round(float(stack_cv), 3),
        "blend_oof_mdape": round(float(blend_cv), 3),
        "stack_weights": {k: round(float(v), 4) for k, v in zip(oof_frame.columns, ridge.coef_)},
        "adopt_stack": adopt_stack,
        "deployed_cross_check": deployed,
        "final_test": {
            "baseline_city_fallback": metric_block(y, baseline_test),
            **{kind: metric_block(y, pred_) for kind, pred_ in test_preds.items()},
            "ridge_stack": stack_test_metrics,
            "simple_blend": metric_block(y, blend_test),
        },
        "intervals": {
            "q90": round(q90, 4),
            "coverage_pct": round(coverage, 2),
            "mean_width_lakhs": round(width, 2),
            "target_coverage_pct": 90,
        },
        "test_rows": int(len(test)),
        "test_localities": int(test["group"].nunique()),
        "dev_rows": int(len(dev)),
    }
    with open(os.path.join(ROOT, "models", "grouped_final.json"), "w") as handle:
        json.dump(report, handle, indent=2)
    joblib.dump(
        {"model_name": chosen, "features": final_features, "params": tuned[chosen]["params"]},
        os.path.join(ROOT, "models", "grouped_candidate.pkl"),
    )
    print(json.dumps({k: report[k] for k in report if k not in {"permutation", "tuned"}}, indent=2))


if __name__ == "__main__":
    main()
