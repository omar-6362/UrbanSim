"""Source-backed spatial queries for the M4 map worker."""

from dataclasses import dataclass
from math import isfinite

from PySide6.QtCore import QObject, Signal, Slot


@dataclass(frozen=True, slots=True)
class SpatialRequest:
    serial: int
    kind: str
    ward_id: int = 1
    longitude: float = 0
    latitude: float = 0
    radius_m: float = 250
    offset: int = 0


class SpatialLookup(QObject):
    result = Signal(object, str)

    def __init__(self, spatial_data):
        super().__init__()
        from pyproj import Transformer

        self._data = spatial_data
        self._to_projected = Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)

    def query(self, request: SpatialRequest) -> str:
        from shapely.geometry import Point

        if request.kind == "footprints":
            if not 0 <= request.offset <= 100_000:
                raise ValueError("Footprint offset is outside the permitted range.")
            buildings = self._data.buildings_in_ward(request.ward_id)
            hits = tuple(buildings["spatial_id"].iloc[request.offset:request.offset + 20])
            return (f"Ward {request.ward_id}: {len(buildings):,} assigned Google Open Buildings v3 footprints. "
                    f"Offset {request.offset}, {len(hits)} shown. Assignment uses a representative point.\n"
                    + ("\n".join(map(str, hits)) or "No footprints on this page."))
        if request.kind != "nodes":
            raise ValueError("Unknown spatial query.")
        lon, lat, radius = request.longitude, request.latitude, request.radius_m
        if not (isfinite(lon) and isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
            raise ValueError("Enter longitude and latitude in WGS84 degrees.")
        if not 1 <= radius <= 1_000:
            raise ValueError("Radius must be between 1 and 1,000 metres.")
        x, y = self._to_projected.transform(lon, lat, errcheck=True)
        if not (isfinite(x) and isfinite(y)):
            raise ValueError("The point cannot be projected into the study coordinate system.")
        point = Point(x, y)
        ward = self._data.find_ward(point)
        ward_label = str(ward["ward_id"]) if ward else "outside the provisional pilot wards"
        near = self._data.nearby_road_nodes(point, radius, limit=10)
        lines = [f"Query point: {lon:.6f}°, {lat:.6f}° (WGS84). Containing ward: {ward_label}.",
                 f"Projected point: {x:,.2f}, {y:,.2f} m (EPSG:32643).",
                 f"Up to 10 OSM-derived graph nodes within {radius:g} m planar distance."]
        for row in near:
            wards = ", ".join(map(str, row["ward_ids"])) or "none recorded"
            lines.append(f"{row['node_id']} · {row['distance_m']:.2f} m · undirected degree {row['degree']} · "
                         f"EPSG:32643 ({row['x']:.2f}, {row['y']:.2f}) m · source ward IDs {wards}")
        if not near:
            lines.append("No mapped graph node found within the radius.")
        return "\n".join(lines)

    @Slot(object)
    def inspect(self, request: SpatialRequest) -> None:
        from pyproj.exceptions import ProjError

        try:
            report = self.query(request)
        except (ValueError, ProjError) as error:
            report = str(error)
        self.result.emit(request, report)
