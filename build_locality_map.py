"""Build a reviewed locality mapping and recompute market rates.

Runtime code reads the committed CSV. It does not fuzzy-match names.
"""

from __future__ import annotations

import os
import re

import pandas as pd

ROOT = os.path.dirname(os.path.abspath(__file__))

# Reviewed aliases, keyed by normalized spelling. Values are normalized canonical keys.
REVIEWED_ALIASES = {
    "whitefiled": "whitefield",
    "whietfield": "whitefield",
    "white field kadugodi": "whitefield",
    "whitefield ecc road": "whitefield",
    "ecc road whitefield": "whitefield",
    "epip area whitefield": "whitefield",
    "electronic city": "electronic city",
    "electronic city phase 1": "electronics city phase 1",
    "electronic city phase ii": "electronics city phase 2",
    "electronics city phase ii": "electronics city phase 2",
    "kanakpura road": "kanakapura road",
    "kanakapura rod": "kanakapura road",
    "sarjapura": "sarjapur",
}

DROP_PATTERNS = (
    "engineering college",
    "california resort",
)


def normalize(value: str) -> str:
    text = str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def display_name(raw: str) -> str:
    text = re.sub(r"\s+", " ", str(raw).strip(" ,"))
    if text.isupper() or text.islower():
        text = text.title()
    return text


def is_junk(norm: str) -> bool:
    return any(pattern in norm for pattern in DROP_PATTERNS) or norm.startswith("near ")


def main():
    listings = pd.read_csv(os.path.join(ROOT, "data", "processed", "listings_adjusted.csv"), low_memory=False)
    listings["norm"] = listings["locality"].map(normalize)
    listings["canonical_key"] = listings["norm"].map(lambda key: REVIEWED_ALIASES.get(key, key))
    listings["junk"] = listings["canonical_key"].map(is_junk)

    rows = []
    for (city, key), group in listings.loc[~listings["junk"]].groupby(["city", "canonical_key"]):
        counts = group["locality"].value_counts()
        canonical = display_name(counts.index[0])
        for raw, count in counts.items():
            rows.append({
                "city": city,
                "raw_locality": raw,
                "canonical_locality": canonical,
                "raw_sample_size": int(count),
                "action": "keep" if raw == canonical else "merge",
            })
    for raw, group in listings.loc[listings["junk"]].groupby("locality"):
        rows.append({
            "city": group["city"].iloc[0],
            "raw_locality": raw,
            "canonical_locality": "",
            "raw_sample_size": int(len(group)),
            "action": "drop",
        })
    mapping = pd.DataFrame(rows).sort_values(["city", "canonical_locality", "raw_locality"])
    mapping.to_csv(os.path.join(ROOT, "data", "processed", "locality_canonical_map.csv"), index=False)

    kept = listings.loc[~listings["junk"]].copy()
    key_to_name = (
        mapping.loc[mapping["action"] != "drop"]
        .drop_duplicates(["city", "canonical_locality"])
    )
    # canonical_key is not in mapping; rebuild from listings
    name_for = {}
    for (city, key), group in kept.groupby(["city", "canonical_key"]):
        name_for[(city, key)] = display_name(group["locality"].value_counts().index[0])
    kept["canonical_locality"] = [name_for[(c, k)] for c, k in zip(kept["city"], kept["canonical_key"])]

    rates = (
        kept.groupby(["city", "canonical_locality"], as_index=False)
        .agg(
            median_rate_sqft=("rate_sqft", "median"),
            sample_size=("rate_sqft", "size"),
            lat=("lat", "median"),
            lon=("lon", "median"),
            hpi_fallback_share=("hpi_fallback_flagged", "mean"),
        )
        .rename(columns={"canonical_locality": "locality"})
    )
    city_rates = kept.groupby("city", as_index=False).agg(
        median_rate_sqft=("rate_sqft", "median"), sample_size=("rate_sqft", "size")
    )
    rates.to_csv(os.path.join(ROOT, "data", "processed", "locality_market_rates.csv"), index=False)
    city_rates.to_csv(os.path.join(ROOT, "data", "processed", "city_market_rates.csv"), index=False)

    before = listings.groupby(["city", "locality"]).ngroups
    after = len(rates)
    merged = int((mapping["action"] == "merge").sum())
    dropped = int((mapping["action"] == "drop").sum())
    print(f"raw locality pairs {before}")
    print(f"canonical localities {after}")
    print(f"raw spellings merged {merged}")
    print(f"raw spellings dropped {dropped}")
    print(rates[(rates.city == "Bangalore") & (rates.locality.str.contains("Whitefield|Sarjapur|Electronics City Phase 1", case=False))][
        ["locality", "sample_size", "median_rate_sqft"]
    ].to_string(index=False))


if __name__ == "__main__":
    main()
