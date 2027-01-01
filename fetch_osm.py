"""Cache OpenStreetMap amenity points for cities in the listing file.

Data (c) OpenStreetMap contributors, ODbL. One Overpass query per city.
"""

from __future__ import annotations

import json
import os
import time

import pandas as pd
import requests

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "data", "processed", "osm")
ENDPOINT = "https://overpass.kumi.systems/api/interpreter"


def city_boxes(min_rows: int = 200) -> pd.DataFrame:
    df = pd.read_csv(os.path.join(ROOT, "data", "raw", "india_house_price_challenge_train.csv"))
    lat = pd.to_numeric(df["LONGITUDE"], errors="coerce")
    lon = pd.to_numeric(df["LATITUDE"], errors="coerce")
    city = df["ADDRESS"].astype(str).str.split(",").str[-1].str.strip()
    frame = pd.DataFrame({"city": city, "lat": lat, "lon": lon}).dropna()
    frame = frame[frame["lat"].between(6, 38) & frame["lon"].between(68, 98)]
    rows = []
    for name, group in frame.groupby("city"):
        if len(group) < min_rows:
            continue
        lat0 = float(group["lat"].median())
        lon0 = float(group["lon"].median())
        rows.append({
            "city": name,
            "south": lat0 - 0.35,
            "north": lat0 + 0.35,
            "west": lon0 - 0.35,
            "east": lon0 + 0.35,
            "n": int(len(group)),
        })
    return pd.DataFrame(rows).sort_values("n", ascending=False)


def classify(tags: dict) -> str | None:
    railway = tags.get("railway", "")
    if railway in {"station", "halt", "subway_entrance"} or tags.get("station") == "subway":
        return "rail"
    amenity = tags.get("amenity", "")
    if amenity == "school":
        return "school"
    if amenity in {"hospital", "clinic"}:
        return "hospital"
    if tags.get("shop") == "mall":
        return "mall"
    if tags.get("leisure") == "park":
        return "park"
    if tags.get("natural") == "water":
        return "lake"
    if tags.get("highway") in {"motorway", "trunk"}:
        return "highway"
    return None


def fetch_city(bbox: str) -> dict[str, list]:
    query = f"""
    [out:json][timeout:90];
    (
      node["railway"~"station|halt|subway_entrance"]({bbox});
      node["station"="subway"]({bbox});
      node["amenity"="school"]({bbox});
      node["amenity"~"hospital|clinic"]({bbox});
      node["shop"="mall"]({bbox});
      node["leisure"="park"]({bbox});
      way["leisure"="park"]({bbox});
      way["natural"="water"]({bbox});
      way["highway"~"motorway|trunk"]({bbox});
    );
    out center;
    """
    response = requests.post(
        ENDPOINT,
        data={"data": query},
        headers={"User-Agent": "heroval-research/1.0"},
        timeout=150,
    )
    response.raise_for_status()
    buckets = {kind: [] for kind in ["rail", "school", "hospital", "mall", "park", "lake", "highway"]}
    for element in response.json().get("elements", []):
        kind = classify(element.get("tags") or {})
        if not kind:
            continue
        lat = element.get("lat") or (element.get("center") or {}).get("lat")
        lon = element.get("lon") or (element.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue
        buckets[kind].append({"lat": lat, "lon": lon, "osm_id": element.get("id")})
    return buckets


def main():
    os.makedirs(OUT, exist_ok=True)
    boxes = city_boxes()
    boxes.to_csv(os.path.join(OUT, "city_bboxes.csv"), index=False)
    for box in boxes.itertuples(index=False):
        done = os.path.join(OUT, f"{box.city.replace(' ', '_')}__done.json")
        if os.path.exists(done):
            continue
        bbox = f"{box.south},{box.west},{box.north},{box.east}"
        for attempt in range(4):
            try:
                buckets = fetch_city(bbox)
                for kind, points in buckets.items():
                    path = os.path.join(OUT, f"{box.city.replace(' ', '_')}__{kind}.json")
                    with open(path, "w") as handle:
                        json.dump(points, handle)
                with open(done, "w") as handle:
                    json.dump({kind: len(points) for kind, points in buckets.items()}, handle)
                print(box.city, {kind: len(points) for kind, points in buckets.items()}, flush=True)
                break
            except Exception as exc:
                print("retry", box.city, exc, flush=True)
                time.sleep(20 * (attempt + 1))
        time.sleep(3)


if __name__ == "__main__":
    main()
