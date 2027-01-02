"""Collateral valuation from real listing-derived locality Market Rates.

Fair Market Value is the Loaded Market Value:
    locality Market Rate x area x (1 + loadings)

Market Rates are median listing price per sq.ft from the cleaned
House Price Prediction Challenge training file. They are asking prices,
not registered deed prices. Circular Rate is used only when the user
supplies it. It is never invented and never used as a silent Market Rate.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

try:
    from loadings import (
        MARKET_BELOW_CIRCULAR_FLAG,
        MarketRateUnavailableError,
        evaluate_market_circular_gap,
    )
except ImportError:
    from app.loadings import (
        MARKET_BELOW_CIRCULAR_FLAG,
        MarketRateUnavailableError,
        evaluate_market_circular_gap,
    )

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MIN_LOCALITY_N = 10

DATA_NOTE = (
    "Locality Market Rates are median listing prices per sq.ft from the "
    "House Price Prediction Challenge file (about 2020) and the Bengaluru House Price Data file "
    "(mostly 2018), adjusted with the RBI House Price Index to Q2 FY2026-27 (Jul-Sep 2026). "
    "Listing prices are not registered transaction prices. "
    "Loadings are a lender policy schedule, to be calibrated with Hero Housing valuation data."
)

# Lender policy schedule. These percentages are defaults for the prototype.
# They are not estimated from the listing files and are not an official circular.
LENDER_POLICY = {
    "floor_high_pct": 2.0,
    "floor_ground_pct": -1.0,
    "amenities_high_pct": 2.0,
    "amenities_low_pct": -2.0,
    "age_over_10_pct": -3.0,
    "corner_or_frontage_pct": 2.0,
    "view_pct": 1.0,
    "parking_pct": 1.0,
    "under_construction_pct": -3.0,
    "not_rera_pct": -2.0,
}


class HeroValEngine:
    def __init__(self, model_path: Optional[str] = None, calib_path: Optional[str] = None):
        model_path = model_path or os.path.join(REPO_ROOT, "models", "grouped_rf.pkl")
        calib_path = calib_path or os.path.join(REPO_ROOT, "models", "conformal_calib.json")
        bundle = joblib.load(model_path)
        if isinstance(bundle, dict):
            self.model = bundle["model"]
            self.model_name = bundle.get("model_name", "extra_trees")
            self.train_locality_rates = bundle.get("locality_rates", {})
            self.train_city_rates = bundle.get("city_rates", {})
            self.global_rate = float(bundle.get("global_rate", 5000))
        else:
            self.model = bundle
            self.model_name = "lightgbm"
            self.train_locality_rates = {}
            self.train_city_rates = {}
            self.global_rate = 5000.0
        with open(calib_path) as f:
            meta = json.load(f)
        grouped_path = os.path.join(REPO_ROOT, "models", "grouped_final.json")
        if os.path.exists(grouped_path):
            with open(grouped_path) as handle:
                self.grouped_final = json.load(handle)
            self.q_90_rel = float(self.grouped_final["intervals"]["q90"])
        else:
            self.grouped_final = {}
            self.q_90_rel = float(meta["q_90_rel"])
        self.feature_cols = meta.get("feature_cols", [])
        self.benchmark = meta.get("benchmark_summary", {})
        rates = pd.read_csv(os.path.join(REPO_ROOT, "data", "processed", "locality_market_rates.csv"))
        city_rates = pd.read_csv(os.path.join(REPO_ROOT, "data", "processed", "city_market_rates.csv"))
        mapping = pd.read_csv(os.path.join(REPO_ROOT, "data", "processed", "locality_canonical_map.csv"))
        self.locality_map = {
            (str(row.city), str(row.raw_locality)): str(row.canonical_locality)
            for row in mapping.itertuples(index=False)
            if row.action != "drop" and str(row.canonical_locality)
        }
        self.hidden_cities = {"Maharashtra"}
        self.locality_rates = {
            (str(row.city), str(row.locality)): row for row in rates.itertuples(index=False)
        }
        self.city_rates = {str(row.city): row for row in city_rates.itertuples(index=False)}
        ref_path = os.path.join(REPO_ROOT, "data", "processed", "knn_reference.csv")
        self.knn_reference = pd.read_csv(ref_path) if os.path.exists(ref_path) else pd.DataFrame()
        self.model_features = bundle.get("features") if isinstance(bundle, dict) else None
        self.micro_markets = {
            f"{city}|{locality}": {
                "city": city,
                "locality": locality,
                "market_rate_sqft": float(row.median_rate_sqft),
                "sample_size": int(row.sample_size),
                "lat": float(row.lat),
                "lon": float(row.lon),
            }
            for (city, locality), row in self.locality_rates.items()
        }

    def list_cities(self) -> List[str]:
        return sorted(city for city in self.city_rates if city not in self.hidden_cities)

    def canonical_locality(self, city: str, locality: str) -> str:
        return self.locality_map.get((city, locality), locality)

    def list_localities(self, city: str) -> List[Dict[str, Any]]:
        rows = []
        for (row_city, locality), row in self.locality_rates.items():
            if row_city == city and int(row.sample_size) >= MIN_LOCALITY_N:
                rows.append({
                    "locality": locality,
                    "median_rate_sqft": round(float(row.median_rate_sqft), 2),
                    "sample_size": int(row.sample_size),
                })
        rows.sort(key=lambda item: (-item["sample_size"], item["locality"]))
        return rows

    def resolve_market_rate(self, prop: Dict[str, Any]) -> Dict[str, Any]:
        city = str(prop.get("city") or "").strip()
        locality = str(prop.get("locality") or prop.get("micro_market") or "").strip()
        locality = self.canonical_locality(city, locality)
        if "|" in locality and not city:
            city, locality = locality.split("|", 1)
        if locality.startswith(city + "_"):
            locality = locality[len(city) + 1 :]

        supplied = prop.get("market_rate_sqft")
        if supplied not in (None, ""):
            rate = float(supplied)
            if rate <= 0:
                raise ValueError("market_rate_sqft must be positive")
            return {
                "city": city,
                "locality": locality,
                "market_rate_sqft": rate,
                "market_rate_source": "user_supplied",
                "market_rate_fallback_used": False,
                "sample_size": None,
                "lat": prop.get("lat"),
                "lon": prop.get("lon"),
            }

        row = self.locality_rates.get((city, locality))
        if row is not None and int(row.sample_size) >= MIN_LOCALITY_N:
            return {
                "city": city,
                "locality": locality,
                "market_rate_sqft": float(row.median_rate_sqft),
                "market_rate_source": "listing_locality_median",
                "market_rate_fallback_used": False,
                "sample_size": int(row.sample_size),
                "lat": float(row.lat),
                "lon": float(row.lon),
            }

        city_row = self.city_rates.get(city)
        if city_row is not None:
            return {
                "city": city,
                "locality": locality,
                "market_rate_sqft": float(city_row.median_rate_sqft),
                "market_rate_source": "listing_city_median_fallback",
                "market_rate_fallback_used": True,
                "sample_size": int(row.sample_size) if row is not None else 0,
                "lat": float(row.lat) if row is not None else prop.get("lat"),
                "lon": float(row.lon) if row is not None else prop.get("lon"),
            }

        raise MarketRateUnavailableError(
            "No Market Rate was supplied and this city/locality is not in the listing-derived rate table."
        )

    def _knn(self, city: str, lat, lon) -> tuple[float, float]:
        city_rows = self.knn_reference[self.knn_reference["city"] == city] if len(self.knn_reference) else self.knn_reference
        fallback = float(city_rows["rate_sqft"].median()) if len(city_rows) else self.global_rate
        if lat is None or lon is None or pd.isna(lat) or pd.isna(lon) or len(city_rows) < 3:
            return fallback, 25.0
        lat1 = np.radians(float(lat))
        lon1 = np.radians(float(lon))
        lat2 = np.radians(city_rows["lat"].to_numpy())
        lon2 = np.radians(city_rows["lon"].to_numpy())
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        a = np.sin(dlat / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
        dist = 6371 * 2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))
        order = np.argsort(dist)[:15]
        return float(np.median(city_rows["rate_sqft"].to_numpy()[order])), float(np.mean(dist[order]))

    def _model_frame(self, prop: Dict[str, Any], resolved: Dict[str, Any]) -> pd.DataFrame:
        city = resolved["city"] or "Unknown"
        lat = resolved.get("lat")
        lon = resolved.get("lon")
        knn_rate, knn_distance = self._knn(city, lat, lon)
        row = {
            "sqft": float(prop["carpet_sqft"]),
            "knn_rate": knn_rate,
            "bhk": int(prop.get("bhk") or 2),
            "city_tier": int(city in {"Mumbai", "Delhi", "Bangalore", "Chennai", "Kolkata", "Hyderabad", "Pune", "Ahmedabad"}),
            "lon": float(lon) if lon is not None and pd.notna(lon) else 78.0,
            "lat": float(lat) if lat is not None and pd.notna(lat) else 20.0,
            "knn_distance_km": knn_distance,
            "rera": int(prop.get("rera_approved") if prop.get("rera_approved") is not None else -1),
        }
        features = self.model_features or list(row)
        return pd.DataFrame([{name: row[name] for name in features}])

    def policy_loadings(self, prop: Dict[str, Any]) -> List[Dict[str, Any]]:
        policy = dict(LENDER_POLICY)
        policy.update(prop.get("lender_policy") or {})
        rows = []
        floor = prop.get("floor")
        total = prop.get("total_floors")
        if floor is not None and total:
            if int(floor) <= 0:
                rows.append({"factor": "Ground floor", "loading_pct": policy["floor_ground_pct"]})
            elif int(floor) >= max(int(total) - 1, 1):
                rows.append({"factor": "High floor", "loading_pct": policy["floor_high_pct"]})
            else:
                rows.append({"factor": "Middle floor", "loading_pct": 0.0})
        amenities = prop.get("amenities_score")
        if amenities is not None:
            if int(amenities) >= 8:
                rows.append({"factor": "Amenities", "loading_pct": policy["amenities_high_pct"]})
            elif int(amenities) <= 3:
                rows.append({"factor": "Amenities", "loading_pct": policy["amenities_low_pct"]})
            else:
                rows.append({"factor": "Amenities", "loading_pct": 0.0})
        if prop.get("age_years") is not None and float(prop.get("age_years")) > 10:
            rows.append({"factor": "Age over 10 years", "loading_pct": policy["age_over_10_pct"]})
        if prop.get("corner_or_frontage"):
            rows.append({"factor": "Corner or frontage", "loading_pct": policy["corner_or_frontage_pct"]})
        if prop.get("view"):
            rows.append({"factor": "View", "loading_pct": policy["view_pct"]})
        if prop.get("parking"):
            rows.append({"factor": "Parking", "loading_pct": policy["parking_pct"]})
        if int(prop.get("under_construction") or 0):
            rows.append({"factor": "Under construction", "loading_pct": policy["under_construction_pct"]})
        if prop.get("rera_approved") is not None and int(prop.get("rera_approved")) == 0:
            rows.append({"factor": "Not marked RERA", "loading_pct": policy["not_rera_pct"]})
        if not rows:
            rows.append({"factor": "No policy loading triggered", "loading_pct": 0.0})
        for row in rows:
            row["basis"] = "lender policy schedule, to be calibrated with Hero Housing valuation data"
        return rows

    def valuate(self, prop_data: Dict[str, Any]) -> Dict[str, Any]:
        prop = dict(prop_data)
        sqft = prop.get("carpet_sqft", prop.get("sqft"))
        if sqft is None:
            sqft = 1200
        sqft = float(sqft)
        if sqft <= 0:
            raise ValueError("carpet_sqft must be positive")
        prop["carpet_sqft"] = sqft

        resolved = self.resolve_market_rate(prop)
        market_rate = resolved["market_rate_sqft"]

        loadings = self.policy_loadings(prop)
        rera = int(prop.get("rera_approved") or 0)
        under = int(prop.get("under_construction") or 0)

        total_loading_pct = sum(item["loading_pct"] for item in loadings)
        unloaded = market_rate * sqft / 100000.0
        loaded_rate = market_rate * (1.0 + total_loading_pct / 100.0)
        loaded_value = loaded_rate * sqft / 100000.0
        for item in loadings:
            item["loading_lakhs"] = round(market_rate * sqft * item["loading_pct"] / 100.0 / 100000.0, 2)

        circle = prop.get("circle_rate_sqft")
        circular_rate = float(circle) if circle not in (None, "") else None
        circular_value = (circular_rate * sqft / 100000.0) if circular_rate else None

        model_pred = float(self.model.predict(self._model_frame(prop, resolved))[0])
        conf_lower = max(model_pred * (1.0 - self.q_90_rel), 0.0)
        conf_upper = model_pred * (1.0 + self.q_90_rel)

        risk_flags: List[str] = []
        review_flags: List[str] = []
        if resolved["market_rate_fallback_used"]:
            review_flags.append(
                "Locality sample is below 10 listings; city median Market Rate used and flagged."
            )
        if under or int(prop.get("ready_to_move") if prop.get("ready_to_move") is not None else 1) == 0:
            risk_flags.append("Under construction or not ready to move: refer for physical valuation.")
        if not rera:
            review_flags.append("Listing is not marked RERA registered.")

        gap = {
            "market_below_circular": False,
            "market_far_above_circular": False,
            "ratio": None,
            "flags": [],
        }
        if circular_value:
            thresholds = {}
            if prop.get("market_below_circular_ratio") is not None:
                thresholds["market_below_circular_ratio"] = prop.get("market_below_circular_ratio")
            if prop.get("market_far_above_circular_ratio") is not None:
                thresholds["market_far_above_circular_ratio"] = prop.get("market_far_above_circular_ratio")
            gap = evaluate_market_circular_gap(
                loaded_value,
                circular_value,
                thresholds or None,
            )
            risk_flags.extend(gap.get("risk_flags") or [])
            review_flags.extend(gap.get("review_flags") or [])
        circular_note = None
        if not circular_value:
            circular_note = (
                "Circular Rate not supplied. Gap checks were not applied. "
                "Enter a published guidance value to compare. No Circular Rate was invented."
            )

        if gap.get("market_below_circular") or risk_flags:
            channel = "RED CHANNEL: PHYSICAL FIELD INSPECTION TRIGGERED"
            ltv = 60
        elif review_flags:
            channel = "AMBER CHANNEL: DESKTOP HYBRID TECHNICAL REVIEW"
            ltv = 70
        else:
            channel = "GREEN CHANNEL: DESK REVIEW CANDIDATE, PHYSICAL VALUATION STILL AVAILABLE"
            ltv = 75

        if gap.get("market_below_circular"):
            decision_rule = (
                "Loaded Market Value is below the Circular Value, so the file is referred for physical valuation."
            )
        elif risk_flags:
            decision_rule = risk_flags[0]
        elif gap.get("market_far_above_circular"):
            decision_rule = (
                "Loaded Market Value is more than 1.5 times the Circular Value, so the file is flagged for review."
            )
        elif review_flags:
            decision_rule = review_flags[0]
        else:
            decision_rule = "No risk or review flag fired, so the file is a desk review candidate."

        return {
            "city": resolved["city"],
            "locality": resolved["locality"],
            "carpet_sqft": sqft,
            "market_rate_sqft": round(market_rate, 2),
            "market_rate_source": resolved["market_rate_source"],
            "market_rate_fallback_used": resolved["market_rate_fallback_used"],
            "market_rate_sample_size": resolved["sample_size"],
            "circular_rate_sqft": circular_rate,
            "unloaded_market_value_lakhs": round(unloaded, 2),
            "total_loading_pct": round(total_loading_pct, 2),
            "loaded_market_rate_sqft": round(loaded_rate, 2),
            "loaded_market_value_lakhs": round(loaded_value, 2),
            "fair_market_value_lakhs": round(loaded_value, 2),
            "lending_value_lakhs": round(loaded_value, 2),
            "government_circle_value_lakhs": round(circular_value, 2) if circular_value else None,
            "model_pred_lakhs": round(model_pred, 2),
            "conf_lower_lakhs": round(conf_lower, 2),
            "conf_upper_lakhs": round(conf_upper, 2),
            "conformal_q90_rel": self.q_90_rel,
            "loading_breakdown": loadings,
            "risk_flags": risk_flags,
            "review_flags": review_flags,
            "market_below_circular": bool(gap.get("market_below_circular")),
            "market_far_above_circular": bool(gap.get("market_far_above_circular")),
            "underwriting_channel": channel,
            "decision_rule": decision_rule,
            "recommended_ltv_pct": ltv,
            "data_note": DATA_NOTE,
            "circular_note": circular_note if not circular_value else None,
            "market_below_circular_flag_text": MARKET_BELOW_CIRCULAR_FLAG,
        }

    def explain_cross_check(self, prop_data: Dict[str, Any]) -> Dict[str, Any]:
        """TreeSHAP explanation of the random-forest cross-check only.

        The collateral value is the loaded Market Rate formula. These
        contributions explain the model estimate, not that formula.
        """
        import shap

        prop = dict(prop_data)
        sqft = float(prop.get("carpet_sqft", prop.get("sqft", 1200)))
        prop["carpet_sqft"] = sqft
        resolved = self.resolve_market_rate(prop)
        frame = self._model_frame(prop, resolved)
        if getattr(self, "_shap_explainer", None) is None:
            self._shap_explainer = shap.TreeExplainer(self.model)
        values = self._shap_explainer.shap_values(frame)
        contributions = [float(v) for v in list(values[0])]
        expected = self._shap_explainer.expected_value
        base = float(expected[0] if hasattr(expected, "__len__") else expected)
        prediction = float(self.model.predict(frame)[0])
        labels = {
            "sqft": "Listed area (sq.ft)",
            "knn_rate": "Nearby comparable rate (₹/sq.ft)",
            "bhk": "BHK",
            "city_tier": "City tier",
            "lon": "Longitude",
            "lat": "Latitude",
            "knn_distance_km": "Distance to comparables (km)",
            "rera": "RERA",
        }
        rows = []
        for name, contribution in zip(frame.columns, contributions):
            rows.append({
                "feature": labels.get(name, name),
                "value": round(float(frame.iloc[0][name]), 4),
                "contribution_lakhs": round(contribution, 2),
            })
        return {
            "explains": "random_forest_cross_check",
            "base_value_lakhs": round(base, 2),
            "prediction_lakhs": round(prediction, 2),
            "contribution_sum_lakhs": round(base + sum(contributions), 2),
            "rows": rows,
        }
