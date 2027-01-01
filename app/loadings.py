"""Property loadings calculated on Market Rate.

Jury feedback for Problem Statement 1: teams used the Circular Rate
(circle rate / guidance value / ready reckoner) for valuation, but
loadings are supposed to be calculated on the Market Rate.

This module keeps that relationship explicit:

* Market Rate is the locality prevailing rate *before* property loadings.
* Each loading rupee amount = loading_percent x Market Rate x area.
* Circular Rate is a statutory / stamp-duty reference and a valuation
  floor. Property loadings are not applied to the Circular Rate.

The loading percentages below are the prototype schedule already used
in this repository (`train_model.py` and the previous explainability
waterfall). They are not official government loading circulars and
must be confirmed in the organisers' clarification session.

The official problem statement text is not stored in this repository.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np


PROTOTYPE_LOADING_SCHEDULE_NOTE = (
    "Prototype loading percentages already used in this repository. "
    "Not an official government loading circular. Confirm the expected "
    "schedule in the organisers' clarification session."
)

MARKET_RATE_SOURCE_NOTES = {
    "user_supplied": (
        "Market Rate was supplied by the caller. Loadings are calculated "
        "on this rate."
    ),
    "prototype_micro_market_baseline": (
        "FLAGGED FALLBACK: no Market Rate was supplied. The engine used "
        "the prototype micro-market baseline already stored in this repo "
        "(synthetic `base_sqft`). This is not a live market quote and is "
        "not the Circular Rate."
    ),
}


class MarketRateUnavailableError(ValueError):
    """Raised when no Market Rate can be resolved without using Circular Rate."""


def _positive_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    return number


def resolve_market_rate(
    prop_data: dict,
    micro_market_info: Optional[dict],
) -> Dict[str, Any]:
    """Resolve the Market Rate used as the loading base.

    Never falls back to the Circular Rate. If the caller does not supply
    a Market Rate, the prototype micro-market baseline is used and flagged.
    """
    supplied = _positive_float(
        prop_data.get("market_rate_sqft", prop_data.get("market_rate"))
    )
    if supplied is not None:
        return {
            "market_rate_sqft": supplied,
            "market_rate_source": "user_supplied",
            "market_rate_fallback_used": False,
            "market_rate_note": MARKET_RATE_SOURCE_NOTES["user_supplied"],
        }

    prototype = None
    if micro_market_info:
        prototype = _positive_float(
            micro_market_info.get("market_rate_sqft", micro_market_info.get("base_sqft"))
        )
    if prototype is not None:
        return {
            "market_rate_sqft": prototype,
            "market_rate_source": "prototype_micro_market_baseline",
            "market_rate_fallback_used": True,
            "market_rate_note": MARKET_RATE_SOURCE_NOTES["prototype_micro_market_baseline"],
        }

    raise MarketRateUnavailableError(
        "Market Rate is required to calculate loadings. "
        "Supply market_rate_sqft. The Circular Rate is not used as a silent substitute."
    )


def resolve_circular_rate(prop_data: dict, micro_market_info: Optional[dict]) -> float:
    supplied = _positive_float(
        prop_data.get("circle_rate_sqft", prop_data.get("circular_rate_sqft"))
    )
    if supplied is not None:
        return supplied
    if micro_market_info:
        fallback = _positive_float(micro_market_info.get("circle_rate"))
        if fallback is not None:
            return fallback
    raise ValueError("Circular Rate is required as a statutory reference.")


def _type_loading_pct(property_type: str, floor: int) -> Tuple[float, str]:
    if property_type == "Independent_House":
        return 0.15, "Independent house / land-component prototype premium (+15%)"
    if property_type == "Commercial_Office":
        return 0.20, "Commercial office prototype premium (+20%)"
    if property_type == "Commercial_Retail":
        if floor == 0:
            return 0.85, "Ground-floor commercial retail prototype premium (+85%)"
        return 0.25, "Upper-floor commercial retail prototype premium (+25%)"
    return 0.0, "Apartment baseline (no property-type loading)"


def compute_loading_schedule(
    *,
    property_type: str,
    floor: int,
    total_floors: int,
    age_years: float,
    road_width_ft: float,
    dist_metro_km: float,
    amenities_score: int,
    rera_approved: int,
    satellite_ndvi: float,
    satellite_rooftop: int,
    flood_hazard_score: int,
) -> List[Dict[str, Any]]:
    """Return prototype loading percentages. Amounts are applied later to Market Rate."""
    type_pct, type_desc = _type_loading_pct(property_type, floor)
    road_pct = (road_width_ft - 30.0) * 0.0035
    metro_pct = 0.18 * float(np.exp(-0.45 * dist_metro_km))
    age_pct = -min(0.28, age_years * 0.012)
    amenities_pct = (amenities_score - 5) * 0.025
    rera_pct = 0.02 if rera_approved == 1 else -0.18
    satellite_pct = (
        (satellite_ndvi - 0.3) * 0.08
        + (satellite_rooftop - 3) * 0.025
        - (flood_hazard_score - 1) * 0.035
    )
    # Floor rise: apartments in taller buildings use the training-generator
    # schedule; other cases keep the previous explainability rule.
    if property_type == "Apartment" and total_floors > 8:
        floor_pct = (floor / total_floors) * 0.06 if total_floors else 0.0
        floor_desc = f"Apartment floor-rise loading on floor {floor} of {total_floors}"
    else:
        floor_pct = 0.04 if floor > 5 else 0.0
        floor_desc = f"Floor-rise loading for floor {floor} of {total_floors}"

    rows = [
        ("property_type", "Property Type", type_pct, type_desc),
        ("road_frontage", "Road Width / Frontage", road_pct, f"{road_width_ft} ft access road"),
        ("metro_proximity", "Metro / Transit Proximity", metro_pct, f"{dist_metro_km} km to metro"),
        ("age", "Building Age / Depreciation", age_pct, f"{age_years} years"),
        ("amenities", "Amenities", amenities_pct, f"Amenities score {amenities_score}/10"),
        ("rera_title", "RERA / Title", rera_pct, "RERA approved" if rera_approved == 1 else "Unapproved layout"),
        (
            "view_environment",
            "View / Environment (satellite proxy)",
            satellite_pct,
            f"NDVI {satellite_ndvi:.2f}, rooftop {satellite_rooftop}/5, flood {flood_hazard_score}/5",
        ),
        ("floor", "Floor Rise", floor_pct, floor_desc),
    ]
    schedule = []
    for key, label, pct, description in rows:
        schedule.append(
            {
                "key": key,
                "factor": label,
                "loading_pct": round(float(pct), 6),
                "description": description,
            }
        )
    return schedule


def apply_loadings_to_rate(base_rate_sqft: float, schedule: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Apply additive percentage loadings to a base rate.

    Each loading amount is loading_pct x base_rate. The caller must pass
    the Market Rate here. Passing the Circular Rate is the method the
    jury said was incorrect; that path is only used for a labelled
    comparison, never as the reported valuation.
    """
    total_pct = sum(item["loading_pct"] for item in schedule)
    loaded_rate = base_rate_sqft * (1.0 + total_pct)
    loadings = []
    for item in schedule:
        amount_sqft = base_rate_sqft * item["loading_pct"]
        loadings.append(
            {
                **item,
                "loading_base": "market_rate",
                "amount_per_sqft_inr": round(amount_sqft, 2),
            }
        )
    return {
        "base_rate_sqft": base_rate_sqft,
        "total_loading_pct": round(total_pct, 6),
        "loaded_rate_sqft": loaded_rate,
        "loadings": loadings,
    }


def compute_loaded_market_valuation(
    *,
    market_rate_sqft: float,
    circular_rate_sqft: float,
    carpet_sqft: float,
    schedule: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute loaded Market Rate valuation and Circular Rate reference values."""
    market_applied = apply_loadings_to_rate(market_rate_sqft, schedule)
    # Labelled counterfactual only: same percentages applied to Circular Rate.
    circular_applied = apply_loadings_to_rate(circular_rate_sqft, schedule)

    unloaded_market_value_lakhs = (market_rate_sqft * carpet_sqft) / 100000.0
    loaded_market_value_lakhs = (market_applied["loaded_rate_sqft"] * carpet_sqft) / 100000.0
    circular_value_lakhs = (circular_rate_sqft * carpet_sqft) / 100000.0
    incorrect_circular_loaded_lakhs = (circular_applied["loaded_rate_sqft"] * carpet_sqft) / 100000.0

    loadings = []
    for item in market_applied["loadings"]:
        amount_lakhs = (item["amount_per_sqft_inr"] * carpet_sqft) / 100000.0
        loadings.append(
            {
                **item,
                "amount_lakhs": round(amount_lakhs, 2),
                "calculated_on": "market_rate",
                "formula": "loading_pct x market_rate_sqft x carpet_sqft",
            }
        )

    floor_applied = loaded_market_value_lakhs < circular_value_lakhs
    reported_value_lakhs = max(loaded_market_value_lakhs, circular_value_lakhs)

    return {
        "market_rate_sqft": round(market_rate_sqft, 2),
        "circular_rate_sqft": round(circular_rate_sqft, 2),
        "unloaded_market_value_lakhs": round(unloaded_market_value_lakhs, 2),
        "total_loading_pct": market_applied["total_loading_pct"],
        "total_loading_lakhs": round(loaded_market_value_lakhs - unloaded_market_value_lakhs, 2),
        "loaded_market_rate_sqft": round(market_applied["loaded_rate_sqft"], 2),
        "loaded_market_value_lakhs": round(loaded_market_value_lakhs, 2),
        "circular_value_lakhs": round(circular_value_lakhs, 2),
        "circular_value_includes_loadings": False,
        "incorrect_circular_loaded_value_lakhs": round(incorrect_circular_loaded_lakhs, 2),
        "statutory_floor_applied": floor_applied,
        "reported_value_lakhs": round(reported_value_lakhs, 2),
        "reported_rate_sqft": round((reported_value_lakhs * 100000.0) / carpet_sqft, 2) if carpet_sqft else 0.0,
        "loadings": loadings,
        "loading_schedule_note": PROTOTYPE_LOADING_SCHEDULE_NOTE,
        "relationship": (
            "Loadings are calculated on the Market Rate. "
            "Circular Rate x area is the statutory reference / floor and does not receive these loadings."
        ),
    }
