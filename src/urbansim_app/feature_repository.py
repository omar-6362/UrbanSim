"""Validated, compact feature attributes and search index for the M4 pilot."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


_LAYERS = frozenset({"wards", "roads", "landuse", "buildings"})
_SEARCH_LIMIT = 20


def _as_scalar(value: Any) -> Any:
    """Convert pandas/numpy values to plain Python values; omit missing data."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    try:
        if value != value:  # NaN without making pandas a repository dependency.
            return None
    except (TypeError, ValueError):
        return None
    return value


def _display_value(value: Any) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:,.3f}".rstrip("0").rstrip(".")
    return str(value)


class GeoFeatureRepository:
    """Hold one attribute record per M4 feature; never expose source frames to JS."""

    def __init__(self, spatial_data: Any) -> None:
        from pyproj import Transformer

        transformer = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)
        frames = {
            "wards": spatial_data.wards,
            "roads": spatial_data.roads,
            "landuse": spatial_data.osm_landuse,
            "buildings": spatial_data.buildings,
        }
        self._features: dict[str, dict[str, dict[str, Any]]] = {layer: {} for layer in _LAYERS}
        self._search_entries: list[dict[str, Any]] = []

        for layer, frame in frames.items():
            geometries = list(frame.geometry)
            anchors = [geometry.representative_point() for geometry in geometries]
            longitudes, latitudes = transformer.transform(
                [point.x for point in anchors], [point.y for point in anchors],
            )
            for (_, row), geometry, longitude, latitude in zip(
                frame.iterrows(), geometries, longitudes, latitudes, strict=True,
            ):
                feature_id = str(row["spatial_id"])
                record = self._make_record(
                    layer, row, geometry, float(longitude), float(latitude), spatial_data,
                )
                self._features[layer][feature_id] = record
                self._search_entries.append(self._search_record(layer, record))

        self.feature_count = sum(len(features) for features in self._features.values())

    def ward_coverage(self) -> list[tuple[str, list[dict[str, str]]]]:
        return [
            (record["label"], [
                item for item in record["attributes"] if item["label"] not in ("Name", "Ward ID")
            ])
            for record in self._features["wards"].values()
        ]

    @staticmethod
    def _make_record(
        layer: str,
        row: Any,
        geometry: Any,
        longitude: float,
        latitude: float,
        spatial_data: Any,
    ) -> dict[str, Any]:
        feature_id = str(row["spatial_id"])
        attributes: list[dict[str, str]] = []
        source: str
        limitations: str

        def add(label: str, value: Any, suffix: str = "") -> None:
            value = _as_scalar(value)
            if value is not None and value != "":
                attributes.append({"label": label, "value": f"{_display_value(value)}{suffix}"})

        if layer == "wards":
            ward_id = int(row["ward_id"])
            ward_name = _as_scalar(row.get("ward_name"))
            label = f"Ward {ward_id}" + (f" · {ward_name}" if ward_name else "")
            add("Ward ID", ward_id)
            add("Name", ward_name)
            add("Area from boundary geometry", geometry.area / 1_000_000, " km²")
            indicator_labels = (
                ("road_length_km", "Mapped road length", " km"),
                ("road_density_km_per_km2", "Road density", " km/km²"),
                ("area_within_100m_of_road_pct", "Area within 100 m of mapped road", "%"),
                ("building_count_representative_point", "Mapped footprints assigned to ward", ""),
                ("building_count_per_km2", "Mapped footprints per km²", ""),
                ("union_mapped_footprint_area_pct", "Mapped footprint coverage", "%"),
                ("osm_landuse_polygon_union_coverage_pct", "OSM land-use polygon coverage", "%"),
            )
            indicators = spatial_data.ward_indicators.get(ward_id, {})
            for key, title, suffix in indicator_labels:
                add(title, indicators.get(key), suffix)
            source = "Provisional GBA/BBMP operational ward layer; see M4 source audit."
            limitations = (
                "These eight study wards are provisional and are not legally certified boundaries. "
                "Mapped footprint counts describe outlines assigned by representative point; they do not measure occupancy."
            )
            search_terms = f"ward {ward_id} {ward_name or ''}"
        elif layer == "roads":
            name = _as_scalar(row.get("name"))
            road_class = _as_scalar(row.get("highway"))
            label = str(name or (f"{road_class} road" if road_class else "OSM road"))
            add("OSM way ID", row.get("osm_id"))
            add("Classification", road_class)
            add("Name", name)
            for field, title in (("surface", "Surface"), ("access", "Access"), ("oneway", "One way"), ("lanes", "Lanes"), ("maxspeed", "Tagged speed limit")):
                add(title, row.get(field))
            add("Mapped geometry length", geometry.length / 1_000, " km")
            source = "OpenStreetMap extract captured 2026-12-10; ODbL attribution applies."
            limitations = "Road tags and coverage may be incomplete; mapped length is the projected source geometry length, not a travel distance."
            search_terms = f"road {feature_id} {row.get('osm_id', '')} {name or ''} {road_class or ''}"
        elif layer == "landuse":
            name = _as_scalar(row.get("name"))
            landuse = _as_scalar(row.get("landuse"))
            natural = _as_scalar(row.get("natural"))
            leisure = _as_scalar(row.get("leisure"))
            classification = landuse or natural or leisure
            label = str(name or classification or "OSM land-use polygon")
            add("OSM feature ID", feature_id)
            add("Name", name)
            add("Land-use tag", landuse)
            add("Natural tag", natural)
            add("Leisure tag", leisure)
            source = "OpenStreetMap extract captured 2026-12-10; ODbL attribution applies."
            limitations = "OSM land-use polygons are sparse tagged features and do not form complete parcel coverage or a harmonized classification."
            search_terms = f"landuse {feature_id} {row.get('osm_id', '')} {name or ''} {landuse or ''} {natural or ''} {leisure or ''}"
        else:
            source_row = int(row["source_row"])
            label = f"Building footprint {source_row}"
            add("Stable feature ID", feature_id)
            add("Footprint area", row.get("area_in_meters"), " m²")
            add("Source confidence", row.get("confidence"))
            source = "Google Open Buildings v3 footprint detected from 2023 imagery."
            limitations = "The source records footprint outlines. Optional 3D uses procedural schematic heights. Measured height, floor count and occupancy are unavailable."
            search_terms = f"building {feature_id} {source_row} {row.get('full_plus_code', '')}"

        return {
            "layer": layer,
            "feature_id": feature_id,
            **({"ward_id": ward_id} if layer == "wards" else {}),
            "label": label,
            "attributes": attributes,
            "source": source,
            "limitations": limitations,
            "longitude": longitude,
            "latitude": latitude,
            "search_terms": search_terms.casefold(),
        }

    @staticmethod
    def _search_record(layer: str, record: dict[str, Any]) -> dict[str, Any]:
        layer_labels = {
            "wards": "Ward",
            "roads": "Road",
            "landuse": "Land use",
            "buildings": "Building footprint",
        }
        short = {
            "wards": "Provisional operational boundary",
            "roads": "OpenStreetMap road",
            "landuse": "Tagged OSM polygon",
            "buildings": "Google Open Buildings v3 footprint",
        }
        return {
            "layer": layer,
            "feature_id": record["feature_id"],
            "label": record["label"],
            "subtitle": f"{layer_labels[layer]} · {short[layer]}",
            "longitude": record["longitude"],
            "latitude": record["latitude"],
            "search_terms": record["search_terms"],
        }

    def inspect(self, layer: str, feature_id: str) -> dict[str, Any] | None:
        """Return one record only after validating its layer and stable ID."""
        if layer not in _LAYERS or not isinstance(feature_id, str) or not 0 < len(feature_id) <= 128:
            return None
        return self._features[layer].get(feature_id)

    def search(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        """Search pre-indexed attribute text and return compact navigation hits."""
        if not isinstance(query, str):
            return []
        query = query.strip().casefold()
        if not query or len(query) > 100:
            return []
        try:
            safe_limit = max(1, min(int(limit), _SEARCH_LIMIT))
        except (TypeError, ValueError, OverflowError):
            return []
        matches = []
        for result in self._search_entries:
            terms = result["search_terms"]
            if query in terms:
                exact_id = (
                    query == result["feature_id"].casefold()
                    or query == result["feature_id"].rsplit(":", 1)[-1].casefold()
                    or query == result["label"].casefold()
                )
                exact_ward = result["layer"] == "wards" and (
                    terms == f"ward {query}" or terms.startswith(f"ward {query} ")
                )
                matches.append((0 if exact_id or exact_ward else 1, result["label"].casefold(), result))
        matches.sort(key=lambda item: (item[0], item[1]))
        return [{key: value for key, value in result.items() if key != "search_terms"}
                for _, _, result in matches[:safe_limit]]
