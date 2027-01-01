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
    "House Price Prediction Challenge training file (Kaggle, GPL-2). "
    "Listing prices are not registered transaction prices."
)


class HeroValEngine:
    def __init__(self, model_path: Optional[str] = None, calib_path: Optional[str] = None):
        model_path = model_path or os.path.join(REPO_ROOT, "models", "heroval_lightgbm.pkl")
        calib_path = calib_path or os.path.join(REPO_ROOT, "models", "conformal_calib.json")
        self.model = joblib.load(model_path)
        with open(calib_path) as f:
            meta = json.load(f)
        self.q_90_rel = float(meta["q_90_rel"])
        self.feature_cols = meta.get("feature_cols", [])
        self.benchmark = meta.get("benchmark_summary", {})
        rates = pd.read_csv(os.path.join(REPO_ROOT, "data", "processed", "locality_market_rates.csv"))
        city_rates = pd.read_csv(os.path.join(REPO_ROOT, "data", "processed", "city_market_rates.csv"))
        self.locality_rates = {
            (str(row.city), str(row.locality)): row for row in rates.itertuples(index=False)
        }
        self.city_rates = {str(row.city): row for row in city_rates.itertuples(index=False)}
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
        return sorted(self.city_rates)

    def list_localities(self, city: str) -> List[Dict[str, Any]]:
        rows = []
        for (row_city, locality), row in self.locality_rates.items():
            if row_city == city:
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

    def _model_frame(self, prop: Dict[str, Any], resolved: Dict[str, Any]) -> pd.DataFrame:
        frame = pd.DataFrame([{
            "city": resolved["city"] or "Unknown",
            "locality": resolved["locality"] or "Unknown",
            "sqft": float(prop["carpet_sqft"]),
            "bhk": int(prop.get("bhk") or 2),
            "rera": int(prop.get("rera_approved") or 0),
            "ready_to_move": int(prop.get("ready_to_move") if prop.get("ready_to_move") is not None else 1),
            "resale": int(prop.get("resale") if prop.get("resale") is not None else 1),
            "under_construction": int(prop.get("under_construction") or 0),
            "posted_by": str(prop.get("posted_by") or "Owner"),
            "bhk_or_rk": str(prop.get("bhk_or_rk") or "BHK"),
            "lat": float(resolved["lat"] if resolved.get("lat") is not None else (prop.get("lat") or 20.0)),
            "lon": float(resolved["lon"] if resolved.get("lon") is not None else (prop.get("lon") or 78.0)),
        }])
        for col in ["city", "locality", "posted_by", "bhk_or_rk"]:
            frame[col] = frame[col].astype("category")
        return frame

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

        # Within-city listing associations for RERA, construction status and
        # resale are near zero once locality is known (see models/listing_loadings.json).
        # They are therefore not applied as invented percentage loadings.
        # Loaded Market Value = locality Market Rate x area x (1 + 0).
        loadings: List[Dict[str, Any]] = [{
            "factor": "No property loading applied",
            "loading_pct": 0.0,
            "note": (
                "Within-city listing medians do not support a stable RERA, "
                "construction, or resale loading after locality is known. "
                "Loadings remain calculated on Market Rate; the applied loading is 0%."
            ),
        }]
        rera = int(prop.get("rera_approved") or 0)
        under = int(prop.get("under_construction") or 0)
        resale = int(prop.get("resale") if prop.get("resale") is not None else 1)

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
            "recommended_ltv_pct": ltv,
            "data_note": DATA_NOTE,
            "circular_note": circular_note if not circular_value else None,
            "market_below_circular_flag_text": MARKET_BELOW_CIRCULAR_FLAG,
        }
