"""Build lightweight GeoJSON assets used by the interactive maps.

Raw files remain untouched.  Run this script after refreshing source data to
regenerate the display/ directory.
"""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DISPLAY = ROOT / "display"
TOLERANCE = 0.00005  # roughly five metres around London


def squared_distance_to_segment(point, start, end):
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    if dx == 0 and dy == 0:
        dx = point[0] - start[0]
        dy = point[1] - start[1]
        return dx * dx + dy * dy
    projection = ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / (dx * dx + dy * dy)
    projection = max(0, min(1, projection))
    px = start[0] + projection * dx
    py = start[1] + projection * dy
    dx = point[0] - px
    dy = point[1] - py
    return dx * dx + dy * dy


def simplify_line(coordinates, tolerance=TOLERANCE):
    if len(coordinates) <= 2:
        return coordinates
    keep = [False] * len(coordinates)
    keep[0] = keep[-1] = True
    stack = [(0, len(coordinates) - 1)]
    tolerance_squared = tolerance * tolerance

    while stack:
        first, last = stack.pop()
        maximum = 0
        index = None
        for candidate in range(first + 1, last):
            distance = squared_distance_to_segment(coordinates[candidate], coordinates[first], coordinates[last])
            if distance > maximum:
                maximum = distance
                index = candidate
        if index is not None and maximum > tolerance_squared:
            keep[index] = True
            stack.append((first, index))
            stack.append((index, last))

    return [point for point, retained in zip(coordinates, keep) if retained]


def simplify_geometry(geometry):
    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if geometry_type == "LineString":
        return {"type": geometry_type, "coordinates": simplify_line(coordinates)}
    if geometry_type == "MultiLineString":
        return {"type": geometry_type, "coordinates": [simplify_line(line) for line in coordinates]}
    return geometry


def read_features(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source)["features"]


def write_feature_collection(path, features):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as output:
        json.dump({"type": "FeatureCollection", "features": features}, output, separators=(",", ":"), ensure_ascii=False)


def build_transport_asset(source_name, output_name, fields):
    features = []
    for source_feature in read_features(ROOT / "transport" / source_name):
        properties = source_feature.get("properties") or {}
        features.append({
            "type": "Feature",
            "properties": {target: properties.get(source, "") for source, target in fields.items()},
            "geometry": simplify_geometry(source_feature["geometry"]),
        })
    write_feature_collection(DISPLAY / output_name, features)


def build_poi_assets():
    category_by_type = {
        "supermarket": "shop", "convenience": "shop", "mall": "shop", "marketplace": "shop",
        "fast_food": "food", "cafe": "food", "bar": "food",
        "hospital": "health", "clinic": "health", "pharmacy": "health",
        "park": "leisure", "sports_centre": "leisure", "fitness_centre": "leisure",
    }
    categories = {category: [] for category in ("shop", "food", "health", "leisure")}
    for source_feature in read_features(ROOT / "poi_london.geojson"):
        properties = source_feature.get("properties") or {}
        geometry = source_feature.get("geometry") or {}
        if geometry.get("type") != "Point" or properties.get("amenity") == "bus_station":
            continue
        if properties.get("railway") in {"station", "subway_entrance"}:
            continue
        poi_type = properties.get("shop") or properties.get("amenity") or properties.get("leisure")
        category = category_by_type.get(poi_type)
        if not category:
            continue
        categories[category].append({
            "type": "Feature",
            "properties": {"category": category, "type": poi_type, "name": properties.get("name") or "(Unnamed)"},
            "geometry": geometry,
        })
    for category, features in categories.items():
        write_feature_collection(DISPLAY / f"poi-{category}.geojson", features)


def main():
    build_transport_asset("Bus_Routes.geojson", "bus-routes.geojson", {"ROUTE": "ROUTE", "RUN_LENGTH": "RUN_LENGTH", "DIRECTION": "DIRECTION"})
    build_transport_asset("Cycle_Routes.geojson", "cycle-routes.geojson", {"ROUTE": "ROUTE", "ROUTE_LENGTH_KM": "ROUTE_LENGTH_KM"})
    build_transport_asset("Bus_Stops.geojson", "bus-stops.geojson", {"STOP_NAME": "STOP_NAME"})
    build_poi_assets()


if __name__ == "__main__":
    main()
