"""Train the collateral cross-check on openly licensed Indian listing data.

Prices are listing / asking prices, not registered sale-deed prices.
"""

from __future__ import annotations

import json
import os

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "data", "raw", "india_house_price_challenge_train.csv")
MODEL_DIR = os.path.join(ROOT, "models")

MIN_LOCALITY_N = 10
RATE_MIN = 1500.0
RATE_MAX = 50000.0
SQFT_MIN = 300.0
SQFT_MAX = 10000.0


def load_and_clean(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    raw_rows = len(df)
    df = df.drop_duplicates()
    # The published file swaps the coordinate column names: LONGITUDE holds latitude.
    lat = pd.to_numeric(df["LONGITUDE"], errors="coerce")
    lon = pd.to_numeric(df["LATITUDE"], errors="coerce")
    df = df.assign(
        lat=lat,
        lon=lon,
        city=df["ADDRESS"].astype(str).str.split(",").str[-1].str.strip(),
        locality=df["ADDRESS"].astype(str).str.split(",").str[0].str.strip(),
        sqft=pd.to_numeric(df["SQUARE_FT"], errors="coerce"),
        price_lakhs=pd.to_numeric(df["TARGET(PRICE_IN_LACS)"], errors="coerce"),
        bhk=pd.to_numeric(df["BHK_NO."], errors="coerce"),
        rera=pd.to_numeric(df["RERA"], errors="coerce").fillna(0).astype(int),
        ready_to_move=pd.to_numeric(df["READY_TO_MOVE"], errors="coerce").fillna(0).astype(int),
        resale=pd.to_numeric(df["RESALE"], errors="coerce").fillna(0).astype(int),
        under_construction=pd.to_numeric(df["UNDER_CONSTRUCTION"], errors="coerce").fillna(0).astype(int),
        posted_by=df["POSTED_BY"].astype(str),
        bhk_or_rk=df["BHK_OR_RK"].astype(str),
    )
    df["rate_sqft"] = df["price_lakhs"] * 100000.0 / df["sqft"]
    cleaned = df[
        df["sqft"].between(SQFT_MIN, SQFT_MAX)
        & df["price_lakhs"].gt(5)
        & df["rate_sqft"].between(RATE_MIN, RATE_MAX)
        & df["lat"].between(6, 38)
        & df["lon"].between(68, 98)
        & df["city"].ne("")
        & df["locality"].ne("")
        & df["bhk"].between(1, 10)
    ].copy()
    cleaned.attrs["raw_rows"] = raw_rows
    cleaned.attrs["deduped_rows"] = len(df)
    return cleaned


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    ape = np.abs(y_pred - y_true) / y_true
    return {
        "n": int(len(y_true)),
        "MdAPE": round(float(np.median(ape) * 100), 2),
        "MAPE": round(float(np.mean(ape) * 100), 2),
        "P10": round(float(np.mean(ape <= 0.10) * 100), 2),
        "P20": round(float(np.mean(ape <= 0.20) * 100), 2),
    }


def fit_model(train: pd.DataFrame) -> lgb.LGBMRegressor:
    model = lgb.LGBMRegressor(
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        subsample=0.85,
        colsample_bytree=0.85,
        random_state=42,
        verbose=-1,
    )
    model.fit(feature_frame(train), train["price_lakhs"])
    return model


FEATURE_COLS = [
    "city",
    "locality",
    "sqft",
    "bhk",
    "rera",
    "ready_to_move",
    "resale",
    "under_construction",
    "posted_by",
    "bhk_or_rk",
    "lat",
    "lon",
]


def feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    out = df[FEATURE_COLS].copy()
    for col in ["city", "locality", "posted_by", "bhk_or_rk"]:
        out[col] = out[col].astype("category")
    return out


def locality_table(df: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        df.groupby(["city", "locality"], as_index=False)
        .agg(
            median_rate_sqft=("rate_sqft", "median"),
            sample_size=("rate_sqft", "size"),
            lat=("lat", "median"),
            lon=("lon", "median"),
        )
    )
    return grouped


def baseline_predict(test: pd.DataFrame, rates: pd.DataFrame, city_rates: pd.Series) -> np.ndarray:
    merged = test.merge(rates, on=["city", "locality"], how="left")
    rate = merged["median_rate_sqft"]
    fallback = merged["city"].map(city_rates)
    rate = rate.fillna(fallback)
    rate = rate.fillna(float(city_rates.median()) if len(city_rates) else 5000.0)
    return (rate * merged["sqft"] / 100000.0).to_numpy()


def evaluate_split(train: pd.DataFrame, test: pd.DataFrame, calib: pd.DataFrame) -> dict:
    model = fit_model(train)
    pred = model.predict(feature_frame(test))
    rates = locality_table(train)
    city_rates = train.groupby("city")["rate_sqft"].median()
    base = baseline_predict(test, rates, city_rates)

    calib_pred = model.predict(feature_frame(calib))
    rel = np.abs(calib_pred - calib["price_lakhs"].to_numpy()) / np.maximum(calib_pred, 1e-6)
    q90 = float(np.quantile(rel, 0.90))
    lower = pred * (1 - q90)
    upper = pred * (1 + q90)
    coverage = float(np.mean((test["price_lakhs"].to_numpy() >= lower) & (test["price_lakhs"].to_numpy() <= upper)) * 100)
    return {
        "model": metrics(test["price_lakhs"], pred),
        "locality_median_baseline": metrics(test["price_lakhs"], base),
        "conformal_q90_rel": round(q90, 4),
        "conformal_coverage_pct": round(coverage, 2),
        "model_object": model,
    }


def main():
    cleaned = load_and_clean(RAW)
    print(f"raw={cleaned.attrs['raw_rows']} deduped={cleaned.attrs['deduped_rows']} cleaned={len(cleaned)}")

    train_val, test = train_test_split(cleaned, test_size=0.20, random_state=42)
    train, calib = train_test_split(train_val, test_size=0.20, random_state=42)
    random_eval = evaluate_split(train, test, calib)

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    groups = cleaned["city"] + " | " + cleaned["locality"]
    train_idx, test_idx = next(splitter.split(cleaned, groups=groups))
    grouped_train_val = cleaned.iloc[train_idx]
    grouped_test = cleaned.iloc[test_idx]
    grouped_train, grouped_calib = train_test_split(grouped_train_val, test_size=0.20, random_state=42)
    grouped_eval = evaluate_split(grouped_train, grouped_test, grouped_calib)

    # Final model on all cleaned rows except a calibration slice, for the demo artifact.
    final_train, final_calib = train_test_split(cleaned, test_size=0.15, random_state=42)
    final_model = fit_model(final_train)
    calib_pred = final_model.predict(feature_frame(final_calib))
    rel = np.abs(calib_pred - final_calib["price_lakhs"].to_numpy()) / np.maximum(calib_pred, 1e-6)
    q90 = float(np.quantile(rel, 0.90))

    rates = locality_table(cleaned)
    city_rates = (
        cleaned.groupby("city", as_index=False)
        .agg(median_rate_sqft=("rate_sqft", "median"), sample_size=("rate_sqft", "size"))
    )
    importance = sorted(
        zip(FEATURE_COLS, final_model.feature_importances_.tolist()),
        key=lambda item: item[1],
        reverse=True,
    )

    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(final_model, os.path.join(MODEL_DIR, "heroval_lightgbm.pkl"))
    rates.to_csv(os.path.join(ROOT, "data", "processed", "locality_market_rates.csv"), index=False)
    city_rates.to_csv(os.path.join(ROOT, "data", "processed", "city_market_rates.csv"), index=False)

    summary = {
        "data_status": "real_listing_prices",
        "price_type": "listing_or_asking_price_not_registered_deed",
        "raw_rows": int(cleaned.attrs["raw_rows"]),
        "cleaned_rows": int(len(cleaned)),
        "cities": int(cleaned["city"].nunique()),
        "localities": int(cleaned.groupby(["city", "locality"]).ngroups),
        "min_locality_n_for_market_rate": MIN_LOCALITY_N,
        "random_holdout": {k: v for k, v in random_eval.items() if k != "model_object"},
        "locality_grouped_holdout": {k: v for k, v in grouped_eval.items() if k != "model_object"},
        "final_conformal_q90_rel": round(q90, 4),
        "feature_importance": [{"feature": name, "importance": int(score)} for name, score in importance],
        "feature_cols": FEATURE_COLS,
    }
    with open(os.path.join(MODEL_DIR, "model_metrics.json"), "w") as f:
        json.dump(summary, f, indent=2)
    with open(os.path.join(MODEL_DIR, "conformal_calib.json"), "w") as f:
        json.dump(
            {
                "q_90_rel": q90,
                "data_status": "real_listing_prices",
                "feature_cols": FEATURE_COLS,
                "benchmark_summary": summary,
            },
            f,
            indent=2,
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
