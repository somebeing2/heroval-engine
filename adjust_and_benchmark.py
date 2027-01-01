"""Time-adjust listing prices with RBI HPI, merge Bengaluru listings, and benchmark models."""

from __future__ import annotations

import json
import os
import re

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupShuffleSplit, train_test_split

ROOT = os.path.dirname(os.path.abspath(__file__))
HPI_DIR = os.path.join(ROOT, "data", "raw", "hpi")

CITY_ALIASES = {
    "bangalore": "Bangalore",
    "bengaluru": "Bangalore",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "delhi ncr": "Delhi",
    "gurgaon": "Gautam Buddha Nagar",
    "gurugram": "Gautam Buddha Nagar",
    "noida": "Gautam Buddha Nagar",
    "greater noida": "Gautam Buddha Nagar",
}

OLD_CITIES = [
    "Ahmedabad", "Bangalore", "Chennai", "Delhi", "Jaipur",
    "Kanpur", "Kochi", "Kolkata", "Lucknow", "Mumbai",
]
NEW_CITIES = OLD_CITIES + [
    "Chandigarh", "Gautam Buddha Nagar", "Ghaziabad", "Hyderabad",
    "Nagpur", "Pune", "Thane", "Thiruvananthapuram",
]


def load_old_city_hpi() -> pd.DataFrame:
    raw = pd.read_csv(os.path.join(HPI_DIR, "housing-rbi-2010.csv"))
    raw["date"] = pd.to_datetime(raw["date"])
    rename = {col: col.split(",")[0] for col in raw.columns if col != "date"}
    return raw.rename(columns=rename)


def load_all_india_old() -> pd.Series:
    raw = pd.read_csv(os.path.join(HPI_DIR, "bis-property-10cities.csv"))
    raw["date"] = pd.to_datetime(raw["date"])
    value_col = [c for c in raw.columns if c != "date"][0]
    return raw.set_index("date")[value_col]


def overlap_mean(series: pd.Series) -> float:
    dates = pd.to_datetime(["2022-04-01", "2022-07-01", "2022-10-01", "2023-01-01"])
    return float(series.loc[dates].mean())


def adjustment_factor(city: str, listing_dates: list[str]) -> dict:
    """Chain old base to Q2 FY2026-27.

    factor = target_new * old_overlap_mean / (100 * old_listing_index)
    """
    city_key = CITY_ALIASES.get(city.strip().lower(), city.strip())
    old = load_old_city_hpi().set_index("date")
    all_india_old = load_all_india_old()
    target = pd.read_csv(os.path.join(HPI_DIR, "hpi_q2_fy2026_27.csv")).set_index("city")

    dates = pd.to_datetime(listing_dates)
    flagged = False
    if city_key in OLD_CITIES:
        listing_index = float(old.loc[dates, city_key].mean())
        overlap = overlap_mean(old[city_key])
        old_source = city_key
    else:
        listing_index = float(all_india_old.loc[dates].mean())
        overlap = overlap_mean(all_india_old)
        old_source = "All India"
        flagged = True

    if city_key in NEW_CITIES:
        target_index = float(target.loc[city_key, "hpi_2022_23_base"])
        target_source = city_key
    else:
        target_index = float(target.loc["All India", "hpi_2022_23_base"])
        target_source = "All India"
        flagged = True

    factor = target_index * overlap / (100.0 * listing_index)
    return {
        "city": city,
        "mapped_city": city_key,
        "old_index_source": old_source,
        "target_index_source": target_source,
        "listing_index_old_base": round(listing_index, 4),
        "overlap_old_base_mean": round(overlap, 4),
        "target_index_q2_fy27": target_index,
        "factor": factor,
        "hpi_fallback_flagged": flagged,
    }


def parse_sqft(value) -> float:
    text = str(value).strip()
    if "-" in text:
        parts = [float(p) for p in text.split("-") if p.strip()]
        return float(np.mean(parts)) if parts else np.nan
    match = re.search(r"[\d.]+", text.replace(",", ""))
    if not match:
        return np.nan
    number = float(match.group())
    lowered = text.lower()
    if "sq. meter" in lowered or "sq.meter" in lowered:
        return number * 10.7639
    if "acre" in lowered:
        return number * 43560
    return number


def clean_india() -> pd.DataFrame:
    df = pd.read_csv(os.path.join(ROOT, "data", "raw", "india_house_price_challenge_train.csv"))
    df = df.drop_duplicates()
    out = pd.DataFrame({
        "source": "house_price_prediction_challenge",
        "city": df["ADDRESS"].astype(str).str.split(",").str[-1].str.strip(),
        "locality": df["ADDRESS"].astype(str).str.split(",").str[0].str.strip(),
        "sqft": pd.to_numeric(df["SQUARE_FT"], errors="coerce"),
        "price_lakhs_raw": pd.to_numeric(df["TARGET(PRICE_IN_LACS)"], errors="coerce"),
        "bhk": pd.to_numeric(df["BHK_NO."], errors="coerce"),
        "rera": pd.to_numeric(df["RERA"], errors="coerce"),
        "ready_to_move": pd.to_numeric(df["READY_TO_MOVE"], errors="coerce"),
        "resale": pd.to_numeric(df["RESALE"], errors="coerce"),
        "under_construction": pd.to_numeric(df["UNDER_CONSTRUCTION"], errors="coerce"),
        "lat": pd.to_numeric(df["LONGITUDE"], errors="coerce"),
        "lon": pd.to_numeric(df["LATITUDE"], errors="coerce"),
        "listing_vintage": "2020-Q2",
    })
    return out


def clean_bengaluru() -> pd.DataFrame:
    df = pd.read_csv(os.path.join(ROOT, "data", "raw", "bengaluru_house_price_data.csv"))
    df = df.drop_duplicates()
    bhk = df["size"].astype(str).str.extract(r"(\d+)")[0]
    ready = df["availability"].astype(str).str.contains("Ready To Move", case=False)
    out = pd.DataFrame({
        "source": "bengaluru_house_price_data",
        "city": "Bangalore",
        "locality": df["location"].astype(str).str.strip(),
        "sqft": df["total_sqft"].map(parse_sqft),
        "price_lakhs_raw": pd.to_numeric(df["price"], errors="coerce"),
        "bhk": pd.to_numeric(bhk, errors="coerce"),
        "rera": np.nan,
        "ready_to_move": ready.astype(int),
        "resale": np.nan,
        "under_construction": (~ready).astype(int),
        "lat": np.nan,
        "lon": np.nan,
        "listing_vintage": "2018",
    })
    return out


def apply_filters(df: pd.DataFrame) -> pd.DataFrame:
    rate = df["price_lakhs_raw"] * 100000.0 / df["sqft"]
    keep = (
        df["sqft"].between(300, 10000)
        & df["price_lakhs_raw"].gt(5)
        & rate.between(1500, 50000)
        & df["bhk"].between(1, 10)
        & df["city"].ne("")
        & df["locality"].ne("")
        & df["locality"].ne("nan")
    )
    return df.loc[keep].copy()


def adjust_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    factors = []
    cache = {}
    adjusted = []
    flags = []
    sources = []
    for row in df.itertuples(index=False):
        key = (row.city, row.listing_vintage)
        if key not in cache:
            dates = ["2020-04-01"] if row.listing_vintage == "2020-Q2" else [
                "2018-01-01", "2018-04-01", "2018-07-01", "2018-10-01"
            ]
            cache[key] = adjustment_factor(row.city, dates)
            factors.append(cache[key])
        info = cache[key]
        adjusted.append(row.price_lakhs_raw * info["factor"])
        flags.append(info["hpi_fallback_flagged"])
        sources.append(info["target_index_source"])
    out = df.copy()
    out["price_lakhs"] = adjusted
    out["hpi_factor"] = [cache[(c, v)]["factor"] for c, v in zip(df["city"], df["listing_vintage"])]
    out["hpi_fallback_flagged"] = flags
    out["hpi_target_source"] = sources
    out["rate_sqft"] = out["price_lakhs"] * 100000.0 / out["sqft"]
    return out, factors


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.maximum(np.asarray(y_pred, dtype=float), 1e-6)
    ape = np.abs(y_pred - y_true) / y_true
    return {
        "n": int(len(y_true)),
        "MdAPE": round(float(np.median(ape) * 100), 2),
        "MAPE": round(float(np.mean(ape) * 100), 2),
        "P10": round(float(np.mean(ape <= 0.10) * 100), 2),
        "P20": round(float(np.mean(ape <= 0.20) * 100), 2),
    }


def add_fold_features(train: pd.DataFrame, other: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    locality = train.groupby(["city", "locality"])["rate_sqft"].median()
    city = train.groupby("city")["rate_sqft"].median()
    global_rate = float(train["rate_sqft"].median())

    def encode(frame):
        keys = list(zip(frame["city"], frame["locality"]))
        loc_rate = [locality.get(key, np.nan) for key in keys]
        city_rate = frame["city"].map(city).fillna(global_rate)
        loc_rate = pd.Series(loc_rate, index=frame.index).fillna(city_rate)
        out = pd.DataFrame({
            "sqft": frame["sqft"],
            "bhk": frame["bhk"],
            "rera": frame["rera"].fillna(-1),
            "ready_to_move": frame["ready_to_move"].fillna(-1),
            "under_construction": frame["under_construction"].fillna(-1),
            "lat": frame["lat"].fillna(frame["lat"].median() if frame["lat"].notna().any() else 20.0),
            "lon": frame["lon"].fillna(frame["lon"].median() if frame["lon"].notna().any() else 78.0),
            "locality_rate_train": loc_rate,
            "city_rate_train": city_rate,
        })
        return out

    return encode(train), encode(other)


def make_models():
    models = {
        "random_forest": RandomForestRegressor(n_estimators=200, min_samples_leaf=3, random_state=42, n_jobs=-1),
        "extra_trees": ExtraTreesRegressor(n_estimators=200, min_samples_leaf=3, random_state=42, n_jobs=-1),
    }
    import lightgbm as lgb
    models["lightgbm"] = lgb.LGBMRegressor(
        n_estimators=300, learning_rate=0.05, num_leaves=31, random_state=42, verbose=-1
    )
    try:
        from xgboost import XGBRegressor
        models["xgboost"] = XGBRegressor(
            n_estimators=300, learning_rate=0.05, max_depth=6, random_state=42, n_jobs=-1, verbosity=0
        )
    except Exception as exc:
        models["xgboost"] = f"not installed: {exc}"
    try:
        from catboost import CatBoostRegressor
        models["catboost"] = CatBoostRegressor(
            iterations=300, learning_rate=0.05, depth=6, random_seed=42, verbose=False
        )
    except Exception as exc:
        models["catboost"] = f"not installed: {exc}"
    return models


def fit_predict(model, x_train, y_train, x_test):
    model.fit(x_train, y_train)
    return model.predict(x_test)


def evaluate_models(train, test, calib) -> dict:
    x_train, x_test = add_fold_features(train, test)
    _, x_calib = add_fold_features(train, calib)
    y_train = train["price_lakhs"].to_numpy()
    y_test = test["price_lakhs"].to_numpy()
    y_calib = calib["price_lakhs"].to_numpy()

    baseline = (x_test["locality_rate_train"] * test["sqft"] / 100000.0).to_numpy()
    results = {"locality_median_baseline": {"metrics": metrics(y_test, baseline)}}

    fitted = {}
    calib_preds = {}
    test_preds = {}
    for name, model in make_models().items():
        if isinstance(model, str):
            results[name] = {"error": model}
            continue
        pred = fit_predict(model, x_train, y_train, x_test)
        cpred = model.predict(x_calib)
        rel = np.abs(cpred - y_calib) / np.maximum(cpred, 1e-6)
        q90 = float(np.quantile(rel, 0.90))
        coverage = float(np.mean((y_test >= pred * (1 - q90)) & (y_test <= pred * (1 + q90))) * 100)
        results[name] = {
            "metrics": metrics(y_test, pred),
            "conformal_q90_rel": round(q90, 4),
            "conformal_coverage_pct": round(coverage, 2),
        }
        fitted[name] = model
        calib_preds[name] = cpred
        test_preds[name] = pred

    # Weighted blend and ridge stack using calibration predictions only.
    names = [n for n in ["lightgbm", "xgboost", "catboost", "random_forest"] if n in test_preds]
    if len(names) >= 2:
        calib_mat = np.column_stack([calib_preds[n] for n in names])
        test_mat = np.column_stack([test_preds[n] for n in names])
        ridge = Ridge(alpha=1.0, positive=True)
        ridge.fit(calib_mat, y_calib)
        stack_pred = ridge.predict(test_mat)
        stack_cal = ridge.predict(calib_mat)
        rel = np.abs(stack_cal - y_calib) / np.maximum(stack_cal, 1e-6)
        q90 = float(np.quantile(rel, 0.90))
        coverage = float(np.mean((y_test >= stack_pred * (1 - q90)) & (y_test <= stack_pred * (1 + q90))) * 100)
        results["ridge_stack"] = {
            "metrics": metrics(y_test, stack_pred),
            "members": names,
            "weights": [round(float(w), 4) for w in ridge.coef_],
            "conformal_q90_rel": round(q90, 4),
            "conformal_coverage_pct": round(coverage, 2),
        }
        blend = test_mat.mean(axis=1)
        blend_cal = calib_mat.mean(axis=1)
        rel = np.abs(blend_cal - y_calib) / np.maximum(blend_cal, 1e-6)
        q90 = float(np.quantile(rel, 0.90))
        coverage = float(np.mean((y_test >= blend * (1 - q90)) & (y_test <= blend * (1 + q90))) * 100)
        results["simple_blend"] = {
            "metrics": metrics(y_test, blend),
            "members": names,
            "conformal_q90_rel": round(q90, 4),
            "conformal_coverage_pct": round(coverage, 2),
        }
    results["_fitted"] = fitted
    return results


def main():
    india = apply_filters(clean_india())
    blr = apply_filters(clean_bengaluru())
    combined = pd.concat([india, blr], ignore_index=True)
    combined = combined.dropna(subset=["city", "locality"])
    combined = combined[combined["locality"].astype(str).str.lower().ne("nan")]
    combined, factors = adjust_prices(combined)
    # Re-filter on adjusted rate so the sanity band applies to current rupees.
    combined = combined[combined["rate_sqft"].between(1500, 80000)].copy()

    train_val, test = train_test_split(combined, test_size=0.20, random_state=42)
    train, calib = train_test_split(train_val, test_size=0.20, random_state=42)
    random_results = evaluate_models(train, test, calib)

    groups = combined["city"] + " | " + combined["locality"]
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    tr_idx, te_idx = next(splitter.split(combined, groups=groups))
    g_train_val, g_test = combined.iloc[tr_idx], combined.iloc[te_idx]
    g_train, g_calib = train_test_split(g_train_val, test_size=0.20, random_state=42)
    grouped_results = evaluate_models(g_train, g_test, g_calib)

    def strip(results):
        return {k: v for k, v in results.items() if k != "_fitted"}

    # Choose cross-check: lowest grouped MdAPE; if stack wins by < 0.5 point, keep simpler LightGBM if close.
    candidates = []
    for name, payload in grouped_results.items():
        if name.startswith("_") or "metrics" not in payload:
            continue
        if name == "locality_median_baseline":
            continue
        candidates.append((payload["metrics"]["MdAPE"], name))
    candidates.sort()
    best_mdape, best_name = candidates[0]
    chosen = best_name
    reason = f"{best_name} had the lowest locality-grouped MdAPE ({best_mdape}%)."
    simpler = [(m, n) for m, n in candidates if n not in {"ridge_stack", "simple_blend", "xgboost", "catboost"}]
    if simpler and simpler[0][0] - best_mdape < 0.5:
        chosen = simpler[0][1]
        reason = (
            f"{best_name} had the lowest grouped MdAPE ({best_mdape}%), but {chosen} "
            f"was within 0.5 point ({simpler[0][0]}%). The simpler model is kept as the cross-check."
        )

    final_train, final_calib = train_test_split(combined, test_size=0.15, random_state=42)
    x_final, x_cal = add_fold_features(final_train, final_calib)
    models = make_models()
    model = models[chosen]
    model.fit(x_final, final_train["price_lakhs"])
    locality_rates = final_train.groupby(["city", "locality"])["rate_sqft"].median().to_dict()
    city_rate_map = final_train.groupby("city")["rate_sqft"].median().to_dict()
    cal_pred = model.predict(x_cal)
    rel = np.abs(cal_pred - final_calib["price_lakhs"].to_numpy()) / np.maximum(cal_pred, 1e-6)
    q90 = float(np.quantile(rel, 0.90))

    rates = (
        combined.groupby(["city", "locality"], as_index=False)
        .agg(
            median_rate_sqft=("rate_sqft", "median"),
            sample_size=("rate_sqft", "size"),
            lat=("lat", "median"),
            lon=("lon", "median"),
            hpi_fallback_share=("hpi_fallback_flagged", "mean"),
        )
    )
    city_rates = combined.groupby("city", as_index=False).agg(
        median_rate_sqft=("rate_sqft", "median"), sample_size=("rate_sqft", "size")
    )
    os.makedirs(os.path.join(ROOT, "data", "processed"), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "models"), exist_ok=True)
    rates.to_csv(os.path.join(ROOT, "data", "processed", "locality_market_rates.csv"), index=False)
    city_rates.to_csv(os.path.join(ROOT, "data", "processed", "city_market_rates.csv"), index=False)
    combined.to_csv(os.path.join(ROOT, "data", "processed", "listings_adjusted.csv"), index=False)
    joblib.dump(
        {
            "model": model,
            "model_name": chosen,
            "locality_rates": {f"{c}|{loc}": float(v) for (c, loc), v in locality_rates.items()},
            "city_rates": {str(k): float(v) for k, v in city_rate_map.items()},
            "global_rate": float(final_train["rate_sqft"].median()),
        },
        os.path.join(ROOT, "models", "heroval_lightgbm.pkl"),
    )

    summary = {
        "india_cleaned_rows": int(len(india)),
        "bengaluru_cleaned_rows": int(len(blr)),
        "combined_rows_after_adjusted_filter": int(len(combined)),
        "target_quarter": "Q2 FY2026-27 (Jul-Sep 2026)",
        "chosen_model": chosen,
        "choice_reason": reason,
        "final_conformal_q90_rel": round(q90, 4),
        "random_holdout": strip(random_results),
        "locality_grouped_holdout": strip(grouped_results),
        "hpi_factors_sample": factors[:8],
    }
    with open(os.path.join(ROOT, "models", "model_metrics.json"), "w") as f:
        json.dump(summary, f, indent=2)
    with open(os.path.join(ROOT, "models", "conformal_calib.json"), "w") as f:
        json.dump({
            "q_90_rel": q90,
            "chosen_model": chosen,
            "feature_cols": list(x_final.columns),
            "benchmark_summary": summary,
            "data_status": "listing_prices_adjusted_with_rbi_hpi",
        }, f, indent=2)
    with open(os.path.join(ROOT, "data", "processed", "hpi_factors.json"), "w") as f:
        json.dump(factors, f, indent=2)
    print(json.dumps({k: summary[k] for k in summary if k not in {"random_holdout", "locality_grouped_holdout"}}, indent=2))
    print("RANDOM")
    for name, payload in strip(random_results).items():
        print(name, payload.get("metrics"), payload.get("conformal_coverage_pct"))
    print("GROUPED")
    for name, payload in strip(grouped_results).items():
        print(name, payload.get("metrics"), payload.get("conformal_coverage_pct"))


if __name__ == "__main__":
    main()
