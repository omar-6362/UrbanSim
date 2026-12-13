"""Prepare a small, local WGS84 display cache from the existing M4 data."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

from urbansim_app.data_paths import DATA_ROOT

PROJECT_ROOT = DATA_ROOT
MAP_DATA_DIR = PROJECT_ROOT / "data" / "processed" / "m7.2_map"
CACHE_VERSION = 2
EXPECTED_FEATURES = {"wards": 8, "roads": 1906, "landuse": 349, "buildings": 26615}
DISPLAY_FIELDS = {
    "wards": ("spatial_id", "ward_id", "ward_name"),
    "roads": ("spatial_id", "osm_id", "name", "highway", "surface", "access", "oneway", "lanes", "maxspeed"),
    "landuse": ("spatial_id", "osm_id", "osm_type", "name", "landuse", "natural", "leisure"),
    "buildings": ("spatial_id", "source_row", "area_in_meters", "confidence"),
}


def schematic_height_metres(spatial_id: str) -> int:
    """Assign a display height using a fixed seed and the footprint's stable ID."""
    digest = hashlib.sha256(f"urbansim-building-height-v1:{spatial_id}".encode("utf-8")).digest()
    bucket = int.from_bytes(digest[:4], "big") % 100
    if bucket < 80:
        minimum, maximum = 3, 12
    elif bucket < 97:
        minimum, maximum = 13, 24
    else:
        minimum, maximum = 25, 36
    return minimum + int.from_bytes(digest[4:8], "big") % (maximum - minimum + 1)


def _source_fingerprint() -> list[dict[str, int | str]]:
    """Return cheap file metadata used to detect changed M4 source files."""
    source_paths = (
        PROJECT_ROOT / "M4_GIS_Audit" / "study_area_2026-12-10" / "operational_study_area.geojson",
        PROJECT_ROOT / "GIS_Source_Inputs" / "South_Study_Area" / "osm_roads.gpkg",
        PROJECT_ROOT / "GIS_Source_Inputs" / "South_Study_Area" / "osm_landuse.gpkg",
        PROJECT_ROOT / "GIS_Source_Inputs" / "South_Study_Area" / "google_open_buildings.gpkg",
    )
    fingerprint = []
    for path in source_paths:
        stat = path.stat()
        fingerprint.append({
            "path": path.relative_to(PROJECT_ROOT).as_posix(),
            "size": stat.st_size,
            "modified_ns": stat.st_mtime_ns,
        })
    return fingerprint


def _cached_manifest(fingerprint: list[dict[str, int | str]]) -> dict[str, Any] | None:
    manifest_path = MAP_DATA_DIR / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if manifest.get("cache_version") != CACHE_VERSION or manifest.get("source_fingerprint") != fingerprint:
        return None
    for layer, count in EXPECTED_FEATURES.items():
        path = MAP_DATA_DIR / f"{layer}.geojson"
        if not path.is_file() or manifest.get("feature_counts", {}).get(layer) != count:
            return None
    return manifest


def ensure_display_data(spatial_data: Any | None = None) -> dict[str, Any]:
    """Validate the M4 layers and create/reuse their EPSG:4326 map cache.

    The source layers stay in EPSG:32643 and are never modified. This derived
    cache is ignored project output, keyed to the source file timestamps/sizes,
    and is rebuilt only when an input changes or a cache file is missing.
    """
    fingerprint = _source_fingerprint()
    cached = _cached_manifest(fingerprint)
    if cached is not None and spatial_data is None:
        return cached

    started = time.perf_counter()
    if spatial_data is None:
        # Delay the GIS stack import until the cache actually needs rebuilding
        # so a shell without the optional map extra still gives a useful error.
        from urbansim.geography import load_south_study_area

        spatial_data = load_south_study_area(PROJECT_ROOT)
    if cached is not None:
        return cached
    spatial = spatial_data
    frames = {
        "wards": spatial.wards,
        "roads": spatial.roads,
        "landuse": spatial.osm_landuse,
        "buildings": spatial.buildings,
    }
    feature_counts: dict[str, int] = {}
    file_sizes: dict[str, int] = {}
    for layer, expected in EXPECTED_FEATURES.items():
        frame = frames[layer]
        if len(frame) != expected:
            raise ValueError(f"M4 {layer} layer has {len(frame)} features; expected {expected}")
        if frame.crs is None or frame.crs.to_epsg() != 32643:
            raise ValueError(f"M4 {layer} layer must use EPSG:32643, got {frame.crs}")
        if frame.geometry.isna().any() or frame.geometry.is_empty.any() or not frame.geometry.is_valid.all():
            raise ValueError(f"M4 {layer} layer contains empty or invalid geometries")
        if frame["spatial_id"].isna().any() or frame["spatial_id"].duplicated().any():
            raise ValueError(f"M4 {layer} layer needs stable, unique spatial IDs")

        display = frame[[*DISPLAY_FIELDS[layer], "geometry"]].copy()
        if layer == "buildings":
            display["schematic_height_m"] = display["spatial_id"].map(schematic_height_metres)
        display = display.set_index("spatial_id", drop=False)
        geojson = display.to_json(drop_id=False, to_wgs84=True).encode("utf-8")
        final_path = MAP_DATA_DIR / f"{layer}.geojson"
        MAP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        temporary_path = final_path.with_suffix(".geojson.tmp")
        temporary_path.write_bytes(geojson)
        os.replace(temporary_path, final_path)
        feature_counts[layer] = len(display)
        file_sizes[layer] = len(geojson)

    wards_wgs84 = spatial.wards.to_crs("EPSG:4326")
    label_points = []
    for _, row in wards_wgs84.iterrows():
        point = row.geometry.representative_point()
        label_points.append({
            "ward_id": int(row["ward_id"]),
            "label": f"WARD {int(row['ward_id'])}",
            "longitude": float(point.x),
            "latitude": float(point.y),
        })
    bounds = wards_wgs84.total_bounds.tolist()
    manifest = {
        "cache_version": CACHE_VERSION,
        "source_crs": "EPSG:32643",
        "display_crs": "EPSG:4326",
        "source_fingerprint": fingerprint,
        "feature_counts": feature_counts,
        "file_sizes_bytes": file_sizes,
        "bounds_wgs84": bounds,
        "ward_label_points": label_points,
        "building_visualization": "flat by default; optional schematic heights are generated for display",
        "build_seconds": round(time.perf_counter() - started, 3),
    }
    manifest_path = MAP_DATA_DIR / "manifest.json"
    temporary_manifest = manifest_path.with_suffix(".json.tmp")
    temporary_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    os.replace(temporary_manifest, manifest_path)
    return manifest
