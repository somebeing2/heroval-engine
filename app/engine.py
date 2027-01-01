import json
import os

import h3
import joblib
import numpy as np
import pandas as pd

try:
    from loadings import (
        MarketRateUnavailableError,
        compute_loaded_market_valuation,
        compute_loading_schedule,
        evaluate_market_circular_gap,
        resolve_circular_rate,
        resolve_gap_thresholds,
        resolve_market_rate,
    )
except ImportError:
    from app.loadings import (
        MarketRateUnavailableError,
        compute_loaded_market_valuation,
        compute_loading_schedule,
        evaluate_market_circular_gap,
        resolve_circular_rate,
        resolve_gap_thresholds,
        resolve_market_rate,
    )

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_MODEL_PATH = os.path.join(REPO_ROOT, "models", "heroval_lightgbm.pkl")
DEFAULT_CALIB_PATH = os.path.join(REPO_ROOT, "models", "conformal_calib.json")


class HeroValEngine:
    def __init__(self, model_path=None, calib_path=None):
        model_path = model_path or DEFAULT_MODEL_PATH
        calib_path = calib_path or DEFAULT_CALIB_PATH
        self.model = joblib.load(model_path)
        with open(calib_path, "r") as f:
            self.calib_data = json.load(f)

        self.q_90_rel = self.calib_data["q_90_rel"]
        self.q_90_abs = self.calib_data["q_90_abs"]
        self.micro_markets = self.calib_data["micro_markets"]
        self.feature_cols = self.calib_data["feature_cols"]

    def valuate(self, prop_data: dict) -> dict:
        city = prop_data.get("city") or "Bengaluru"
        micro_market = prop_data.get("micro_market") or "Bengaluru_Whitefield"
        micro_market_fallback_used = micro_market not in self.micro_markets
        minfo = self.micro_markets.get(micro_market, self.micro_markets["Bengaluru_Whitefield"])
        if micro_market_fallback_used:
            micro_market = "Bengaluru_Whitefield"

        carpet_sqft = float(1200 if prop_data.get("carpet_sqft") is None else prop_data.get("carpet_sqft"))
        if carpet_sqft <= 0:
            raise ValueError("carpet_sqft must be greater than zero.")
        prop_type = prop_data.get("property_type") or "Apartment"
        bhk = int(prop_data.get("bhk") if prop_data.get("bhk") is not None else 2)
        floor = int(prop_data.get("floor") if prop_data.get("floor") is not None else 4)
        total_floors = int(prop_data.get("total_floors") if prop_data.get("total_floors") is not None else 12)
        if total_floors < 1:
            raise ValueError("total_floors must be at least 1.")
        if floor > total_floors:
            raise ValueError("floor cannot be greater than total_floors.")
        age_years = float(prop_data.get("age_years") if prop_data.get("age_years") is not None else 3.0)
        road_width_ft = float(prop_data.get("road_width_ft") if prop_data.get("road_width_ft") is not None else 40.0)
        dist_metro_km = float(prop_data.get("dist_metro_km") if prop_data.get("dist_metro_km") is not None else 1.2)
        amenities_score = int(prop_data.get("amenities_score") if prop_data.get("amenities_score") is not None else 7)
        rera_approved = int(prop_data.get("rera_approved") if prop_data.get("rera_approved") is not None else 1)

        satellite_ndvi = float(prop_data.get("satellite_ndvi") if prop_data.get("satellite_ndvi") is not None else 0.38)
        satellite_density = float(prop_data.get("satellite_density") if prop_data.get("satellite_density") is not None else 0.65)
        satellite_rooftop = int(prop_data.get("satellite_rooftop") if prop_data.get("satellite_rooftop") is not None else 4)
        flood_hazard_score = int(prop_data.get("flood_hazard_score") if prop_data.get("flood_hazard_score") is not None else 1)

        lat = float(prop_data.get("lat") or minfo["lat"])
        lon = float(prop_data.get("lon") or minfo["lon"])

        try:
            h3_res8 = h3.geo_to_h3(lat, lon, 8) if hasattr(h3, "geo_to_h3") else h3.latlng_to_cell(lat, lon, 8)
        except Exception:
            h3_res8 = "8860145a33fffff"

        market_meta = resolve_market_rate(prop_data, minfo)
        market_rate_sqft = float(market_meta["market_rate_sqft"])
        circle_rate_sqft = resolve_circular_rate(prop_data, minfo)
        h3_comp_median_sqft = float(prop_data.get("h3_comp_median_sqft") or minfo["base_sqft"])
        circle_to_comp_ratio = circle_rate_sqft / h3_comp_median_sqft if h3_comp_median_sqft > 0 else 0.70

        schedule = compute_loading_schedule(
            property_type=prop_type,
            floor=floor,
            total_floors=total_floors,
            age_years=age_years,
            road_width_ft=road_width_ft,
            dist_metro_km=dist_metro_km,
            amenities_score=amenities_score,
            rera_approved=rera_approved,
            satellite_ndvi=satellite_ndvi,
            satellite_rooftop=satellite_rooftop,
            flood_hazard_score=flood_hazard_score,
        )
        loaded = compute_loaded_market_valuation(
            market_rate_sqft=market_rate_sqft,
            circular_rate_sqft=circle_rate_sqft,
            carpet_sqft=carpet_sqft,
            schedule=schedule,
        )

        row = {
            "city": city,
            "property_type": prop_type,
            "carpet_sqft": carpet_sqft,
            "bhk": bhk,
            "floor": floor,
            "total_floors": total_floors,
            "age_years": age_years,
            "road_width_ft": road_width_ft,
            "dist_metro_km": dist_metro_km,
            "amenities_score": amenities_score,
            "rera_approved": rera_approved,
            "circle_rate_sqft": circle_rate_sqft,
            "satellite_ndvi": satellite_ndvi,
            "satellite_density": satellite_density,
            "satellite_rooftop": satellite_rooftop,
            "flood_hazard_score": flood_hazard_score,
            "h3_comp_median_sqft": h3_comp_median_sqft,
            "circle_to_comp_ratio": circle_to_comp_ratio,
            "lat": lat,
            "lon": lon,
        }

        df_in = pd.DataFrame([row])
        df_in["city"] = df_in["city"].astype("category")
        df_in["property_type"] = df_in["property_type"].astype("category")

        model_pred_lakhs = float(self.model.predict(df_in)[0])
        pred_lakhs = float(loaded["loaded_market_value_lakhs"])
        pred_inr = pred_lakhs * 100000.0
        rate_sqft = pred_inr / carpet_sqft if carpet_sqft > 0 else 0.0
        gap = evaluate_market_circular_gap(
            pred_lakhs,
            loaded["circular_value_lakhs"],
            resolve_gap_thresholds(prop_data),
        )

        # Conformal interval is calibrated on the LightGBM cross-check, not on Loaded Market Value.
        # Do not lift the lower bound to the Circular Value: that can put the interval above the model estimate.
        conf_lower_lakhs = max(model_pred_lakhs * (1 - self.q_90_rel), 0.0)
        conf_upper_lakhs = model_pred_lakhs * (1 + self.q_90_rel)
        margin_error_pct = round(self.q_90_rel * 100, 1)

        realizable_value_lakhs = round(pred_lakhs * 0.88, 2)
        distressed_fsv_lakhs = round(pred_lakhs * 0.72, 2)
        circle_val_lakhs = loaded["circular_value_lakhs"]

        conf_score = 92.0
        if rera_approved == 0:
            conf_score -= 18.0
        if road_width_ft < 25:
            conf_score -= 10.0
        if flood_hazard_score >= 3:
            conf_score -= 12.0
        if age_years > 15:
            conf_score -= 8.0
        if circle_rate_sqft / rate_sqft < 0.40:
            conf_score -= 6.0
        conf_score = max(min(round(conf_score, 1), 98.0), 45.0)

        if conf_score >= 82:
            data_density_tier = "Tier A (High Comp Density & Clear Title Zone)"
        elif conf_score >= 65:
            data_density_tier = "Tier B (Moderate Density - Satellite Verified)"
        else:
            data_density_tier = "Tier C (Sparse Data / High Dispersion)"

        risk_flags = []
        if rera_approved == 0:
            risk_flags.append("Non-RERA / Unapproved Layout Risk (-18% discount applied)")
        if road_width_ft < 20:
            risk_flags.append(f"Sub-standard Access Road ({road_width_ft} ft < 20 ft threshold)")
        if flood_hazard_score >= 3:
            risk_flags.append(f"Elevated Flood / Waterlogging Hazard (Score: {flood_hazard_score}/5)")
        if circle_val_lakhs / pred_lakhs < 0.45:
            risk_flags.append("High Registry-to-Market Disparity (Potential cash component / under-reporting)")
        if age_years > 20:
            risk_flags.append(f"Aging Structure ({age_years} yrs - residual economic life reduced)")
        if micro_market_fallback_used:
            risk_flags.append("Unknown micro-market: prototype fallback locality used; refer to valuer")
        if market_meta["market_rate_fallback_used"]:
            review_note = "Market Rate was not supplied; synthetic prototype baseline used"
        else:
            review_note = None
        risk_flags.extend(gap["risk_flags"])
        review_flags = list(gap["review_flags"])
        if review_note:
            review_flags.append(review_note)

        if gap["market_below_circular"]:
            decision = "RED CHANNEL: PHYSICAL FIELD INSPECTION TRIGGERED"
            decision_code = "PHYSICAL_INSPECT"
            decision_color = "rose"
            action_desc = (
                "Loaded Market Value is below Circular Value. "
                "Refer to a valuer for physical valuation. Do not raise the collateral value to the Circular Rate. "
                "Indicative LTV capped at 60% in this prototype."
            )
            recommended_ltv_pct = 60
            inspection_saved_inr = 0
            tat_hours = 48.0
        elif conf_score >= 80 and len(risk_flags) == 0 and len(review_flags) == 0:
            decision = "GREEN CHANNEL: DESK REVIEW CANDIDATE, PHYSICAL VALUATION STILL AVAILABLE"
            decision_code = "APPROVE_STP"
            decision_color = "emerald"
            action_desc = (
                "Decision-support only. A credit officer may rely on this digital estimate for a lower-risk file, "
                "but physical valuation is not eliminated. Indicative LTV 75% is a prototype cap, not a statutory maximum. "
                "Apply the prevailing RBI loan-to-value limit for the loan amount."
            )
            recommended_ltv_pct = 75
            inspection_saved_inr = 2500
            tat_hours = 0.1
        elif (conf_score >= 65 and len(risk_flags) <= 2) or (len(review_flags) > 0 and len(risk_flags) == 0 and conf_score >= 65):
            decision = "AMBER CHANNEL: DESKTOP HYBRID TECHNICAL REVIEW"
            decision_code = "DESKTOP_REVIEW"
            decision_color = "amber"
            action_desc = "Refer to an in-house technical reviewer before sanction. Indicative LTV capped at 70% in this prototype."
            if review_flags:
                action_desc = (
                    "Flagged for review. Desktop technical sign-off is required before relying on the Loaded Market Value. "
                    "Indicative LTV capped at 70% in this prototype."
                )
            recommended_ltv_pct = 70
            inspection_saved_inr = 1800
            tat_hours = 0.5
        else:
            decision = "RED CHANNEL: PHYSICAL FIELD INSPECTION TRIGGERED"
            decision_code = "PHYSICAL_INSPECT"
            decision_color = "rose"
            action_desc = "Refer to a valuer for physical inspection. Use a conservative collateral value. Indicative LTV capped at 60% in this prototype."
            recommended_ltv_pct = 60
            inspection_saved_inr = 0
            tat_hours = 48.0

        explainability_factors = [
            {
                "factor": "Unloaded Market Rate Base",
                "impact_lakhs": loaded["unloaded_market_value_lakhs"],
                "impact_type": "baseline",
                "description": (
                    f"Market Rate ₹{market_rate_sqft:,.0f}/sqft × {carpet_sqft:,.0f} sq.ft "
                    f"({market_meta['market_rate_source']})"
                ),
            }
        ]
        for item in loaded["loadings"]:
            explainability_factors.append(
                {
                    "factor": item["factor"],
                    "impact_lakhs": item["amount_lakhs"],
                    "impact_type": "positive" if item["amount_lakhs"] >= 0 else "negative",
                    "description": (
                        f"{item['description']}: {item['loading_pct'] * 100:.2f}% of Market Rate"
                    ),
                }
            )
        return {
            "property_summary": {
                "city": city,
                "micro_market": micro_market,
                "property_type": prop_type,
                "carpet_sqft": carpet_sqft,
                "bhk": bhk,
                "floor_spec": f"Floor {floor} of {total_floors}",
                "coordinates": {"lat": lat, "lon": lon},
                "h3_index": str(h3_res8),
            },
            "valuation_output": {
                "fair_market_value_lakhs": round(pred_lakhs, 2),
                "fair_market_value_inr": round(pred_inr, 0),
                "rate_per_sqft_inr": round(rate_sqft, 0),
                "realizable_value_lakhs": realizable_value_lakhs,
                "forced_sale_value_lakhs": distressed_fsv_lakhs,
                "haircut_note": "Realizable value at 88% of FMV and forced-sale value at 72% of FMV are prototype haircuts, not verified NHB formulae.",
                "government_circle_value_lakhs": circle_val_lakhs,
                "circular_rate_sqft": round(circle_rate_sqft, 2),
                "market_rate_sqft": round(market_rate_sqft, 2),
                "market_rate_source": market_meta["market_rate_source"],
                "market_rate_fallback_used": market_meta["market_rate_fallback_used"],
                "market_rate_note": market_meta["market_rate_note"],
                "unloaded_market_value_lakhs": loaded["unloaded_market_value_lakhs"],
                "loaded_market_value_lakhs": loaded["loaded_market_value_lakhs"],
                "total_loading_pct": loaded["total_loading_pct"],
                "total_loading_lakhs": loaded["total_loading_lakhs"],
                "lending_value_lakhs": gap["lending_value_lakhs"],
                "loaded_to_circular_ratio": gap["loaded_to_circular_ratio"],
                "market_below_circular": gap["market_below_circular"],
                "market_far_above_circular": gap["market_far_above_circular"],
                "gap_thresholds": gap["thresholds"],
                "circular_value_includes_loadings": False,
                "incorrect_circular_loaded_value_lakhs": loaded["incorrect_circular_loaded_value_lakhs"],
                "model_estimated_value_lakhs": round(model_pred_lakhs, 2),
                "market_to_circle_ratio": round(pred_lakhs / circle_val_lakhs, 2) if circle_val_lakhs > 0 else 1.0,
                "valuation_method": "loaded_market_rate",
                "relationship": loaded["relationship"],
            },
            "loading_breakdown": {
                "loading_base": "market_rate",
                "market_rate_sqft": round(market_rate_sqft, 2),
                "circular_rate_sqft": round(circle_rate_sqft, 2),
                "schedule_note": loaded["loading_schedule_note"],
                "loadings": loaded["loadings"],
                "where_real_market_rates_come_from": [
                    "Registered sale deeds from state IGRS portals (consideration / area)",
                    "Deflated portal comparables after asking-price discount",
                    "Lender empanelled valuer surveys and recent same-project transactions",
                    "NHB RESIDEX / locality market indices as a cross-check, not a substitute for a locality Market Rate",
                ],
            },
            "conformal_confidence": {
                "confidence_score": conf_score,
                "confidence_tier": data_density_tier,
                "coverage_guarantee": "Prototype 90% conformal band on the LightGBM cross-check, calibrated on synthetic holdout data. Not a guarantee on live transactions.",
                "confidence_score_note": "Heuristic file-quality score, not a calibrated probability of valuation accuracy.",
                "interval_applies_to": "model_estimated_value_lakhs",
                "lower_bound_lakhs": round(conf_lower_lakhs, 2),
                "upper_bound_lakhs": round(conf_upper_lakhs, 2),
                "margin_error_pct": margin_error_pct,
                "model_estimated_value_lakhs": round(model_pred_lakhs, 2),
            },
            "lender_underwriting_decision": {
                "decision": decision,
                "decision_code": decision_code,
                "decision_color": decision_color,
                "action_desc": action_desc,
                "recommended_ltv_pct": recommended_ltv_pct,
                "max_eligible_loan_lakhs": round(distressed_fsv_lakhs * (recommended_ltv_pct / 100.0), 2),
                "inspection_cost_saved_inr": inspection_saved_inr,
                "underwriting_tat_hours": tat_hours,
                "risk_flags": risk_flags,
                "review_flags": review_flags,
                "lending_value_lakhs": gap["lending_value_lakhs"],
            },
            "explainability_waterfall": explainability_factors,
            "satellite_geospatial_intelligence": {
                "ndvi_greenery_index": satellite_ndvi,
                "builtup_density_ratio": satellite_density,
                "rooftop_structural_grade": satellite_rooftop,
                "flood_hazard_index": flood_hazard_score,
                "road_width_ft": road_width_ft,
                "metro_distance_km": dist_metro_km,
            },
        }


# Re-export for callers that want the error type.
__all__ = ["HeroValEngine", "MarketRateUnavailableError"]
