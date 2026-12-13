# M4 geospatial integration: usage and data notes

## Scope

M4 provides a provisional, technically usable geography for the South corporation pilot. It is a separate domain from `economy`, `simulation`, and `finance`. Loading geography does not create agents, change economic entity classes, post transactions, or modify the Ledger.

The operational area is eight contiguous South corporation wards (ward IDs **1, 2, 3, 4, 5, 6, 46, 47**), covering approximately **5.81 km²** in the declared/projected working CRS **EPSG:32643**. It was selected from the repaired provisional 369-ward reference. This is a study-area choice for a college simulation, not legal certification of boundaries. The operational GeoJSON and excluded-ward register remain in `M4_GIS_Audit/study_area_2026-12-10/`.

## Public Python interface

```python
from urbansim.economy import EconomyConfig, initialize_economy
from urbansim.geography import (
    EntityLocationReference,
    SpatialData,
    load_south_study_area,
)

initial = initialize_economy(EconomyConfig())
spatial: SpatialData = load_south_study_area()
ward_feature = spatial.wards.iloc[0]
ward_id = int(ward_feature["ward_id"])
point = ward_feature.geometry.representative_point()
ward = spatial.find_ward(point)
buildings = spatial.buildings_in_ward(ward_id)
indicators = spatial.indicators_for_ward(ward_id)
nearby_nodes = spatial.nearby_road_nodes(point, radius_m=1000, limit=10)

# Use only UUIDs from entities that the economy initializer created.
initialized_entity_ids = set(initial.state.individuals) | set(initial.state.households)
existing_individual_id = sorted(initial.state.individuals, key=str)[0]
reference = EntityLocationReference(
    entity_id=existing_individual_id,
    ward_id=ward_id,
    # Add a building_id or road_node_id only when that link is explicitly known.
)
spatial.associate_initialized_entity_locations(initialized_entity_ids, [reference])
assert spatial.location_for_entity(existing_individual_id) == reference
```

Callers must select entity UUIDs from initialized simulation state. Spatial query points must use EPSG:32643. `load_south_study_area()` reads the canonical D: project paths by default. Optional `project_root`, `study_dir`, `input_dir`, and `product_dir` parameters support local test layouts.

| Interface | Behavior |
|---|---|
| `load_south_study_area(...)` | Loads the operational ward GeoJSON; OSM roads and land-use polygons; Google Open Buildings footprints; ward indicator CSV; and prepared topology/routing GraphML. Checks the exact ward set and vector CRS. |
| `find_ward(point)` | Returns ward attributes for a Shapely `Point` in EPSG:32643, or `None` outside the study area. The lowest ward ID wins a shared-boundary tie. |
| `buildings_in_ward(ward_id)` | Returns a copy of building footprints whose representative point is assigned to that ward. |
| `nearby_road_nodes(point, radius_m, limit=10)` | Returns nearest topology nodes within a planar metre radius, ordered by distance then node ID. It is a proximity query, not routing or travel-time analysis. |
| `indicators_for_ward(ward_id)` | Returns a copy of the prepared row of ward-level indicators. |
| `associate_initialized_entity_locations(entity_ids, references)` | Validates a batch against caller-supplied initialized UUIDs and the loaded wards, building footprints, and road graph, then registers it in memory. The batch is all-or-nothing; repeating an identical association is safe, while conflicting or duplicate associations fail. |
| `associate_entity_location(reference)` / `location_for_entity(entity_id)` | Adds or retrieves one in-memory UUID-keyed location reference. This lower-level M4 method validates spatial references but does not check that the UUID belongs to initialized economy state. |

`SpatialData` exposes `wards`, `roads`, `road_graph` (undirected topology), `routing_graph` (directed arcs), `buildings`, `osm_landuse`, and `ward_indicators`. Spatial IDs are derived from source or prepared IDs: `ward:<id>`, `osm_way:<id>`, `open_building:<source_row>`, `osm_<type>:<id>`, graph node IDs, and graph segment IDs. These are stable for the preserved inputs and processing output; they are not database primary keys.

Associations use distinct conventions: road features list wards with positive-length intersection; OSM land-use polygons list wards with positive-area intersection; building `ward_id` and `ward_ids` currently reflect the same representative-point assignment (lowest-ID ward on a tie), and the `buildings_in_ward` query uses that field; graph nodes list wards containing their point. A boundary-crossing footprint can geometrically cross another ward while retaining only its representative-point ward association. Ward-level counts therefore follow the prepared indicator convention.

M5.1 adds `associate_initialized_entity_locations(...)` for explicit references to already initialized entities. The caller supplies the initialized individual and/or household UUIDs and a reference for each entity to associate. The full batch is validated before any reference is stored. Ward IDs must exist in the loaded ward layer and indicator table; optional building IDs must identify a footprint assigned to that ward by M4's representative-point convention; optional road-node IDs must exist in the loaded topology graph. The association is deterministic because no random assignment is performed. Repeating the same batch is idempotent; duplicate entity references or a conflicting prior association are rejected.

Only provide building references when an independent, explicit source establishes that association. A footprint does not establish household or individual occupancy. No household membership, economic entity, account, transaction, or Ledger record is changed. The registry is runtime-only and is not persisted; location does not yet affect simulation decisions.

## Pilot layers and attribution

| Layer used by M4 | Local source/product | Attribution and date | Use and limitation |
|---|---|---|---|
| Ward boundaries | Filtered operational GeoJSON from the repaired provisional 369-ward reference | GBA/BBMP GeoServer source recorded in earlier audit files; legal source revision and corrigenda incorporation remain unresolved | Eight-ward study geography only; not a legally certified boundary set. |
| Roads and road graph | `osm_roads.gpkg`; `road_topology.graphml`; `road_routing.graphml` | OpenStreetMap, extract snapshot 2026-12-10 14:12:06 UTC, ODbL; [attribution and licence](https://www.openstreetmap.org/copyright) | OSM classes/tags are retained. Missing access, speed, and one-way tags limit route interpretation. The module loads prepared graphs and does not solve routes. |
| Building footprints | `google_open_buildings.gpkg` | Google Open Buildings v3; detected from 2023 imagery; [CC BY 4.0 or ODbL 1.0 terms](https://sites.research.google/gr/open-buildings/) | Footprints and confidence only. They do not measure floors, occupancy, households, businesses, or economic activity. |
| OSM land use | `osm_landuse.gpkg` | Same OSM snapshot and ODbL attribution as roads | Sparse tagged polygons; original OSM fields remain authoritative observations. The module does not force a harmonized class. |
| Ward spatial indicators | `ward_spatial_indicators.csv` | Derived in the dated M4 spatial integration processing; see `M4_GIS_Audit/spatial_integration_2026-12-10/` | Per-ward road length, building counts/areas, ESA WorldCover pixel proportions, and KSRSAC polygon-union coverage. Derived measurements inherit source coverage and classification limits. Third-party reuse terms for this table remain unresolved. [Data setup](REPRODUCIBILITY.md) |
| ESA WorldCover | Used in the derived indicator table; source tile retained in inputs | ESA WorldCover 2021 v200, 10 m; [CC BY 4.0 and attribution guidance](https://esa-worldcover.org/en/data-access) | Land-cover proportions, not parcel land use; 2021 vintage. The runtime loader does not open the raster directly. |
| KSRSAC urban land use | Preserved as `bengaluru_landuse.gpkg`; not loaded by the runtime module | Layer label says 2017; revision/lineage and reuse licence unresolved | Optional only. Do not redistribute or treat as a required dependency until terms are confirmed. |

See `M4_GIS_Audit/study_area_enrichment_2026-12-10/enrichment_report.md` for source processing, licence notes, counts, and limitations; `M4_GIS_Audit/spatial_integration_2026-12-10/integration_readiness_report.md` and its manifest for measured outputs and processing parameters. These reports are preserved. The earlier metadata-only readiness review is superseded for technical integration by the later spatial integration artifacts, while source/legal uncertainty remains unresolved.

## Limitations

- Boundary/source revision and legal incorporation are unresolved; the pilot is provisional.
- The processing CRS is EPSG:32643 as declared by the input data. Coordinates and query points must be in that CRS; queries use planar metres.
- OSM topology may contain disconnected components, unmatched crossings, and incomplete tags. Nearby-node queries do not imply a connected route.
- Open Buildings are detected outlines, not a complete or occupancy-validated building register.
- OSM land use and ESA land cover have different definitions, coverage, and vintages. Class proportions are descriptive, not accuracy estimates.
- KSRSAC reuse terms remain unresolved and its layer is excluded from the loader.
- Population, households, businesses, prices, floor area, accessibility costs, and agents are not inferred or generated by M4.
- Entity location references are in-memory only. Persistence, relocation behavior, temporal building/road changes, routing, and economic effects of location belong to later work.




