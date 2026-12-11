"""Load the provisional South study-area geography for UrbanSim.

This module is intentionally separate from simulation state and finance. It reads
existing M4 products and maintains optional entity-to-location references in a
small in-memory registry keyed by each simulation entity's UUID.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable
from uuid import UUID

import geopandas as gpd
import networkx as nx
import pandas as pd
from shapely.geometry import Point
from shapely.strtree import STRtree

PROJECT_ROOT = Path(__file__).resolve().parents[3]
AUDIT_ROOT = PROJECT_ROOT / "M4_GIS_Audit"
INPUT_ROOT = PROJECT_ROOT / "GIS_Source_Inputs" / "South_Study_Area"
STUDY_DIR = AUDIT_ROOT / "study_area_2026-12-10"
PRODUCT_DIR = AUDIT_ROOT / "spatial_integration_2026-12-10"
EXPECTED_WARDS = (1, 2, 3, 4, 5, 6, 46, 47)
TARGET_CRS = "EPSG:32643"


@dataclass(frozen=True)
class EntityLocationReference:
    """Optional geography links for an existing simulation entity."""

    entity_id: UUID
    ward_id: int
    building_id: str | None = None
    road_node_id: str | None = None


@dataclass
class SpatialData:
    """Study-area layers, graphs, indicators, and optional entity locations."""

    wards: gpd.GeoDataFrame
    roads: gpd.GeoDataFrame
    road_graph: nx.MultiGraph
    routing_graph: nx.MultiDiGraph
    buildings: gpd.GeoDataFrame
    osm_landuse: gpd.GeoDataFrame
    ward_indicators: dict[int, dict[str, Any]]
    _entity_locations: dict[UUID, EntityLocationReference] = field(default_factory=dict)
    _ward_tree: STRtree = field(init=False, repr=False)
    _ward_shapes: list = field(init=False, repr=False)
    _ward_ids: list[int] = field(init=False, repr=False)
    _road_node_tree: STRtree = field(init=False, repr=False)
    _road_node_ids: list[str] = field(init=False, repr=False)
    _road_node_points: list[Point] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._ward_shapes = list(self.wards.geometry)
        self._ward_ids = list(map(int, self.wards["ward_id"]))
        self._ward_tree = STRtree(self._ward_shapes)
        self._road_node_ids = sorted(map(str, self.road_graph.nodes))
        self._road_node_points = [
            Point(float(self.road_graph.nodes[node]["x"]), float(self.road_graph.nodes[node]["y"]))
            for node in self._road_node_ids
        ]
        self._road_node_tree = STRtree(self._road_node_points)

    def find_ward(self, point: Point) -> dict[str, Any] | None:
        """Return the containing ward properties; boundary ties use lowest ID."""
        if not isinstance(point, Point):
            raise TypeError("point must be a Shapely Point in EPSG:32643")
        matches = sorted(
            (int(i) for i in self._ward_tree.query(point, predicate="covered_by")),
            key=lambda i: self._ward_ids[i],
        )
        if not matches:
            return None
        row = self.wards.iloc[matches[0]]
        return {key: value for key, value in row.drop(labels="geometry").to_dict().items()}

    def buildings_in_ward(self, ward_id: int) -> gpd.GeoDataFrame:
        """Return footprints assigned to a ward by representative point."""
        self._require_ward(ward_id)
        return self.buildings.loc[self.buildings["ward_id"] == int(ward_id)].copy()

    def indicators_for_ward(self, ward_id: int) -> dict[str, Any]:
        """Return measured indicators for one ward."""
        self._require_ward(ward_id)
        return dict(self.ward_indicators[int(ward_id)])

    def nearby_road_nodes(self, point: Point, radius_m: float, limit: int = 10) -> list[dict[str, Any]]:
        """Return closest graph nodes within a planar EPSG:32643 radius."""
        if not isinstance(point, Point):
            raise TypeError("point must be a Shapely Point in EPSG:32643")
        if radius_m < 0 or limit < 0:
            raise ValueError("radius_m and limit must be non-negative")
        found: list[dict[str, Any]] = []
        for index in self._road_node_tree.query(point.buffer(radius_m), predicate="intersects"):
            i = int(index)
            node_id = self._road_node_ids[i]
            node = self.road_graph.nodes[node_id]
            distance = point.distance(self._road_node_points[i])
            if distance <= radius_m:
                found.append({
                    "node_id": node_id,
                    "x": float(node["x"]),
                    "y": float(node["y"]),
                    "distance_m": float(distance),
                    "degree": int(self.road_graph.degree(node_id)),
                    "ward_ids": tuple(node.get("ward_ids", ())),
                })
        return sorted(found, key=lambda item: (item["distance_m"], item["node_id"]))[:limit]

    def associate_entity_location(self, reference: EntityLocationReference) -> None:
        """Register one optional location without changing an economic entity."""
        self._validate_entity_location_reference(reference)
        self._entity_locations[reference.entity_id] = reference

    def associate_initialized_entity_locations(
        self,
        initialized_entity_ids: Iterable[UUID],
        references: Iterable[EntityLocationReference],
    ) -> None:
        """Register explicit locations for existing entities as one validated batch.

        The caller supplies UUIDs from initialized simulation state and explicit
        location references. This method never creates or modifies economic
        entities, and it does not infer locations from spatial features.
        """
        initialized_ids = tuple(initialized_entity_ids)
        if any(not isinstance(entity_id, UUID) for entity_id in initialized_ids):
            raise TypeError("initialized_entity_ids must contain UUIDs")
        initialized_id_set = set(initialized_ids)

        batch = tuple(references)
        if any(not isinstance(reference, EntityLocationReference) for reference in batch):
            raise TypeError("references must contain EntityLocationReference values")
        if any(not isinstance(reference.entity_id, UUID) for reference in batch):
            raise TypeError("entity_id must be a UUID")
        reference_ids = [reference.entity_id for reference in batch]
        if len(reference_ids) != len(set(reference_ids)):
            raise ValueError("an entity can appear only once in a location batch")

        for reference in batch:
            if reference.entity_id not in initialized_id_set:
                raise ValueError(f"entity_id is not present in initialized entities: {reference.entity_id}")
            self._validate_entity_location_reference(reference)
            previous = self._entity_locations.get(reference.entity_id)
            if previous is not None and previous != reference:
                raise ValueError("an initialized entity already has a different location reference")

        self._entity_locations.update((reference.entity_id, reference) for reference in batch)

    def location_for_entity(self, entity_id: UUID) -> EntityLocationReference | None:
        """Look up an entity's optional location reference."""
        return self._entity_locations.get(entity_id)

    def _validate_entity_location_reference(self, reference: EntityLocationReference) -> None:
        if not isinstance(reference, EntityLocationReference):
            raise TypeError("reference must be an EntityLocationReference")
        if not isinstance(reference.entity_id, UUID):
            raise TypeError("entity_id must be a UUID")
        self._require_ward(reference.ward_id)
        if reference.building_id is not None:
            building = self.buildings.loc[self.buildings["spatial_id"] == reference.building_id]
            if (
                building.empty
                or pd.isna(building.iloc[0]["ward_id"])
                or int(building.iloc[0]["ward_id"]) != reference.ward_id
            ):
                raise ValueError("building_id must identify a footprint associated with ward_id")
        if reference.road_node_id is not None and reference.road_node_id not in self.road_graph:
            raise ValueError("road_node_id is not present in the road graph")

    def _require_ward(self, ward_id: int) -> None:
        normalized_id = int(ward_id)
        loaded_ward_ids = set(map(int, self.wards["ward_id"]))
        if normalized_id not in loaded_ward_ids or normalized_id not in self.ward_indicators:
            raise KeyError(f"Unknown study-area ward: {ward_id}")


def _assign_intersecting_wards(frame: gpd.GeoDataFrame, wards: gpd.GeoDataFrame, *, mode: str) -> list[tuple[int, ...]]:
    """Associate each geometry with wards it intersects, preserving edge/polygon cases."""
    shapes = list(wards.geometry)
    ids = list(map(int, wards["ward_id"]))
    tree = STRtree(shapes)
    assignments: list[tuple[int, ...]] = []
    for geometry in frame.geometry:
        if geometry is None or geometry.is_empty:
            assignments.append(())
            continue
        candidates = sorted(int(i) for i in tree.query(geometry, predicate="intersects"))
        if mode == "length":
            selected = [ids[i] for i in candidates if geometry.intersection(shapes[i]).length > 0]
        elif mode == "area":
            selected = [ids[i] for i in candidates if geometry.intersection(shapes[i]).area > 0]
        else:
            raise ValueError(f"Unknown association mode: {mode}")
        assignments.append(tuple(sorted(set(selected))))
    return assignments


def _load_graph(path: Path, directed: bool) -> nx.MultiGraph | nx.MultiDiGraph:
    graph = nx.read_graphml(path, force_multigraph=True)
    if directed and not graph.is_directed():
        raise ValueError(f"Expected directed routing graph at {path}")
    if not directed and graph.is_directed():
        raise ValueError(f"Expected undirected topology graph at {path}")
    for node_id, attributes in graph.nodes(data=True):
        attributes["x"] = float(attributes["x"])
        attributes["y"] = float(attributes["y"])
        attributes["spatial_id"] = f"road_node:{node_id}"
    for u, v, key, attributes in graph.edges(keys=True, data=True):
        attributes["spatial_id"] = f"road_segment:{attributes.get('segment_id', key)}"
    return graph


def load_south_study_area(
    project_root: Path | str = PROJECT_ROOT,
    *,
    study_dir: Path | str | None = None,
    input_dir: Path | str | None = None,
    product_dir: Path | str | None = None,
) -> SpatialData:
    """Read the eight South wards and the previously prepared spatial products."""
    root = Path(project_root)
    study = Path(study_dir) if study_dir else root / "M4_GIS_Audit" / STUDY_DIR.name
    inputs = Path(input_dir) if input_dir else root / "GIS_Source_Inputs" / "South_Study_Area"
    products = Path(product_dir) if product_dir else root / "M4_GIS_Audit" / PRODUCT_DIR.name

    wards = gpd.read_file(study / "operational_study_area.geojson", engine="pyogrio").sort_values("ward_id").reset_index(drop=True)
    roads = gpd.read_file(inputs / "osm_roads.gpkg", layer="roads", engine="pyogrio").sort_values("osm_id").reset_index(drop=True)
    buildings = gpd.read_file(inputs / "google_open_buildings.gpkg", layer="footprints", engine="pyogrio").sort_values("source_row").reset_index(drop=True)
    landuse = gpd.read_file(inputs / "osm_landuse.gpkg", layer="landuse_polygons", engine="pyogrio").sort_values(["osm_type", "osm_id"]).reset_index(drop=True)
    indicators_frame = pd.read_csv(products / "ward_spatial_indicators.csv")

    if tuple(sorted(map(int, wards["ward_id"]))) != EXPECTED_WARDS or len(wards) != 8:
        raise ValueError("Operational ward boundaries do not match the expected eight-ward study area")
    for name, frame in (("wards", wards), ("roads", roads), ("buildings", buildings), ("OSM land use", landuse)):
        if frame.crs is None or frame.crs.to_epsg() != 32643:
            raise ValueError(f"{name} must use EPSG:32643, got {frame.crs}")

    wards["spatial_id"] = wards["ward_id"].map(lambda value: f"ward:{int(value)}")
    roads["spatial_id"] = roads["osm_id"].map(lambda value: f"osm_way:{int(value)}")
    buildings["spatial_id"] = buildings["source_row"].map(lambda value: f"open_building:{int(value)}")
    landuse["spatial_id"] = landuse.apply(lambda row: f"osm_{row['osm_type']}:{int(row['osm_id'])}", axis=1)
    for name, frame in (("ward", wards), ("road", roads), ("building", buildings), ("OSM land-use", landuse)):
        if frame["spatial_id"].duplicated().any():
            raise ValueError(f"{name} spatial IDs are not unique")

    roads["ward_ids"] = _assign_intersecting_wards(roads, wards, mode="length")
    landuse["ward_ids"] = _assign_intersecting_wards(landuse, wards, mode="area")
    shapes = list(wards.geometry)
    ward_ids = list(map(int, wards["ward_id"]))
    ward_tree = STRtree(shapes)
    building_wards: list[int | None] = []
    for geometry in buildings.geometry:
        if geometry is None or geometry.is_empty:
            building_wards.append(None)
            continue
        point = geometry.representative_point()
        owners = sorted((int(i) for i in ward_tree.query(point, predicate="covered_by")), key=lambda i: ward_ids[i])
        building_wards.append(ward_ids[owners[0]] if owners else None)
    buildings["ward_id"] = pd.array(building_wards, dtype="Int64")
    buildings["ward_ids"] = [(int(value),) if value is not None else () for value in building_wards]

    topology = _load_graph(products / "road_topology.graphml", directed=False)
    routing = _load_graph(products / "road_routing.graphml", directed=True)
    for node_id, attrs in topology.nodes(data=True):
        point = Point(attrs["x"], attrs["y"])
        matches = sorted((int(i) for i in ward_tree.query(point, predicate="covered_by")), key=lambda i: ward_ids[i])
        attrs["ward_ids"] = tuple(ward_ids[i] for i in matches)
    for node_id, attrs in routing.nodes(data=True):
        if node_id in topology:
            attrs["ward_ids"] = topology.nodes[node_id]["ward_ids"]
        else:
            point = Point(attrs["x"], attrs["y"])
            matches = sorted((int(i) for i in ward_tree.query(point, predicate="covered_by")), key=lambda i: ward_ids[i])
            attrs["ward_ids"] = tuple(ward_ids[i] for i in matches)

    indicators = {
        int(row["ward_id"]): {key: value for key, value in row.items()}
        for row in indicators_frame.to_dict(orient="records")
    }
    if set(indicators) != set(EXPECTED_WARDS):
        raise ValueError("Ward indicator rows do not match the eight operational wards")
    return SpatialData(wards, roads, topology, routing, buildings, landuse, indicators)


