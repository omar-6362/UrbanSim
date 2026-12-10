# UrbanSim M4 acceptance record: geospatial integration

**Status:** M4 geospatial integration is complete for a provisional eight-ward South study-area pilot as of 2026-12-10. This is technical acceptance for a college simulation, not legal boundary certification.

## Accepted

- The operational study area contains wards **1, 2, 3, 4, 5, 6, 46, 47** and remains separate from the full 369-ward reference and excluded-ward register.
- The D: Python environment loads the ward boundaries, OSM roads and land-use polygons, Google Open Buildings footprints, prepared topology and routing graphs, and the eight-row ward indicator table.
- The loader checks expected ward identities and EPSG:32643; it preserves source fields and provides stable source-derived spatial IDs and ward associations.
- Public queries support ward lookup, buildings by ward, nearby road nodes, and ward indicators. Optional UUID-keyed entity location references remain outside economic entities and financial/accounting structures.
- GIS data, spatial indicators, graphs, source provenance, and technical limitations are documented in `docs/M4_GEOGRAPHY.md` and the dated M4 audit folders.
- Focused integration tests and the complete project suite pass; results are recorded below after the closure run.

## Deferred or unresolved

- Legal source revision, correction incorporation, and issuer confirmation for the provisional ward boundaries.
- KSRSAC reuse terms; that layer remains optional and is not loaded by the integration module.
- Reliable road routing, turn restrictions, access costs, and full treatment of disconnected or grade-separated links.
- Building occupancy, floors, residents, households, firms, and economic activity; none is inferred from footprints.
- Persistent entity-location records, migration/location choice, and any location-dependent economic behavior.
- Expansion beyond the eight-ward South pilot, agent creation, ML, and simulation coupling.

No economic rules, accounting invariants, or simulation entities were modified for M4 closure. No GIS dataset or earlier audit report was overwritten.

## First M5 task

The current M1/M3 documents do not define an M5 scope. Proposed first M5 task: specify and implement a small **location-reference integration contract** for existing initialized individuals or households. Inputs should be existing entity UUIDs and explicit ward/building/node references; validate references and deterministic repeatability, while keeping location metadata outside the Ledger. Do not generate population counts from footprints or undocumented `TOT_P`. Confirm this proposed scope against the approved M5 roadmap before implementation.

## Closure verification

- Canonical interpreter: `D:\UrbanSim\.venv\Scripts\python.exe`.
- Import/load check: **PASS** — D:\ interpreter loaded D:\ module; all 7 required files exist; 8 wards, 1,906 roads, 6,340 topology edges, 12,181 routing arcs, 26,615 footprints, 349 OSM land-use polygons, and 8 indicator rows loaded.
- Focused spatial tests: **PASS** — 2 passed in 8.32 seconds.
- Full suite: **PASS** — 168 passed in 64.84 seconds.


