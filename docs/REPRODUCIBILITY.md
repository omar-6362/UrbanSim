# Reproduce UrbanSim from GitHub

## Checkout and install

Use a writable checkout on 64-bit Windows with Python 3.13. The app resolves GIS and saved experiments relative to the source checkout or the portable executable. The editable install keeps source mode pointed at the checkout.

```powershell
git clone https://github.com/omar-6362/UrbanSim.git
Set-Location UrbanSim
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -c constraints-windows-py313.txt -e ".[desktop,map,dev]"
.venv\Scripts\python.exe -m pip check
```

The Windows constraints record the exact dependency versions tested with Python 3.13.17. The extras in `pyproject.toml` determine what pip installs, and the constraints fix the versions selected for those packages. The Python simulation initializes its synthetic economy from configuration and seed. [Desktop setup](M7.1_SETUP.md) · [Windows build and demo guide](M7.5_DESKTOP_GUIDE.md)

## Verify the original data

The checkout supplies all seven original M4 inputs and all 49 original M6 files at their runtime paths. Run the verifier from the checkout root to check all 56 files by size and SHA-256.

```powershell
.venv\Scripts\python.exe Scripts\verify_project_data.py
```

First launch builds the display cache in `data/processed/m7.2_map/`.

## File audit at 1111ff5

All seven M4 files were untracked. All 49 original M6 files were excluded by `data/processed/*`. The manifest records every path, exact byte count and SHA-256, including the 40 individual checkpoint files. [Version 1 manifest](../data/distribution-v1.json)

| Original M4 file | Bytes | Provenance and distribution |
|---|---:|---|
| `GIS_Source_Inputs/South_Study_Area/osm_roads.gpkg` | 708,608 | Git. OSM contributors, 2026-12-10 14:12:06 UTC snapshot, clipped to the South pilot and projected to EPSG:32643. ODbL 1.0. [OSM attribution](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| `GIS_Source_Inputs/South_Study_Area/osm_landuse.gpkg` | 249,856 | Git. Land-use polygons from the same OSM snapshot and clipping. ODbL 1.0. [OSM attribution](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| `GIS_Source_Inputs/South_Study_Area/google_open_buildings.gpkg` | 7,495,680 | Git. Google Research Open Buildings v3, S2 tile `3baf`, 2023 imagery, clipped and reprojected for the pilot. Distributed here under CC BY 4.0, one of Google's two published options. [Dataset and attribution](https://sites.research.google/gr/open-buildings/) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `M4_GIS_Audit/spatial_integration_2026-12-10/road_topology.graphml` | 5,549,660 | Git. UrbanSim undirected topology derived from that OSM road snapshot, including OSM node IDs where matched and synthetic IDs at other vertices. ODbL 1.0. [OSM attribution](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| `M4_GIS_Audit/spatial_integration_2026-12-10/road_routing.graphml` | 9,525,375 | Git. UrbanSim directed graph derived from the same OSM road snapshot using the tagged directions. ODbL 1.0. [OSM attribution](https://www.openstreetmap.org/copyright) · [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) |
| `M4_GIS_Audit/study_area_2026-12-10/operational_study_area.geojson` | 46,781 | Git, with unresolved reuse terms. Eight wards selected from the repaired provisional GBA/BBMP GeoServer `ward_369_final` response. Exact source revision, legal boundary status and redistribution permission remain unresolved. The original 369-feature response hash is `690997c52b8569871213dae20cca305a7138dc990983279a75f3f850d6b0aa62`. |
| `M4_GIS_Audit/spatial_integration_2026-12-10/ward_spatial_indicators.csv` | 3,910 | Git, with unresolved reuse terms. Original per-ward metrics derived from the provisional boundaries, OSM, Google Open Buildings, ESA WorldCover 2021 v200 and KSRSAC. The CSV includes `ksrsac_polygon_union_coverage_pct`. The saved KSRSAC layer metadata gives no reuse grant. [K-GIS data exchange protocol](https://ksrsac.in/web/sites/default/files/projects/2018-02/K-GIS%20Data%20Exchange%20Protocol.pdf#page=22) · [ESA WorldCover attribution and terms](https://esa-worldcover.org/en/data-access) |

The open M4 files contain clipped OSM or Google features and OSM-derived graphs. The clipping uses the common pilot extent. The original WFS boundary dataset and KSRSAC source data are kept outside that group. OSM-derived databases are offered in full at their Git paths under the ODbL. Credit **© OpenStreetMap contributors**, **Google Research Open Buildings v3**, and, for the indicator data, **© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium**. [M4 geography and limitations](M4_GEOGRAPHY.md)

The maintainer authorized including the two prepared ward files in this repository. Third-party redistribution permission has yet to be established. The ODbL and CC BY notices for the other GIS inputs do not grant rights to these two files. Check the applicable source terms before redistributing them.

All M6 files are UrbanSim's project-generated, synthetic default-scale results for 2026–2030. They use the simulation's code and seeded parameters, with no GIS, empirical input or live service. Include all 49 in Git. The project has no repository-wide reuse license at the audited commit. The maintainer can publish project-owned material and should record the intended downstream permissions for code and synthetic results. [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository)

| Original M6 artifact under `data/processed/m6/default_scale_five_seed/` | Bytes | Use |
|---|---:|---|
| `demand_increase_monthly.csv` | 209,462 | Dashboard and validation |
| `financial_availability_monthly.csv` | 210,628 | Dashboard and validation |
| `production_constraint_monthly.csv` | 154,921 | Dashboard and validation |
| `wage_tax_sensitivity_monthly.csv` | 168,079 | Dashboard and validation |
| `m6_descriptive_summary.csv` | 5,365 | Dashboard and validation |
| `m6_manifest.json` | 65,399 | Dashboard, recorded scenarios and configurations |
| `m6_monthly_paired_differences.csv` | 554,790 | Dashboard and validation |
| `m6_per_seed_paired_differences.csv` | 27,760 | Dashboard and validation |
| `m6_report.md` | 2,343 | Original human-readable evaluation |
| `checkpoints/` | 815,514 | 20 CSVs and 20 JSON sidecars for original pairs. Per-file sizes and hashes are in the manifest. |

### Distribution size

| Contents | Size |
|---|---:|
| GitHub commit `1111ff5` file content | 2,861,464 bytes |
| Seven original M4 files in Git | 23,579,870 bytes |
| 49 original M6 files in Git | 2,214,261 bytes |

The candidate source tree is approximately 27.3 MiB, or 5.65 MiB ZIP-compressed, excluding Git history. The largest new Git file is the 9.08 MiB routing graph. Ordinary Git can carry these files without Git LFS. [GitHub file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)

### Other files inspected

- The checkout already contains the Python packaging metadata, both Python packages, Windows builder and Pyogrio hook, pytest tests, and local MapLibre JS/CSS/worker and Inter fonts with their BSD 3-Clause and OFL 1.1 notices. No Node build, database, GIS server, trained model, local `pip.ini`, or map cache is required. Synthetic test inputs are generated by the tests. The optional portable executable is generated from the published package requirements and local data. Its third-party wheel licenses apply independently if that executable is redistributed. [Bundled web notices](../src/urbansim_app/web/vendor/NOTICE.md)
- The historical M4 preprocessing and legal audit folders are a separate research workflow. The runtime and automated M4 acceptance tests load the prepared products listed above. They do not use the full raw or repaired 369-ward reference, source notifications and maps, KSRSAC GeoPackage and raw chunks, or the clipped and raw WorldCover rasters. Keep the preserved originals and staging scripts for research. The historical scripts use local paths and a QGIS/GDAL Python 3.12 environment. A rerun of the entire source acquisition and legal reconciliation would require those historical snapshots and their permissions.
- The two large open upstream tiles can use their existing versioned provider downloads for optional research. The Google `3baf_buildings.csv.gz` is **568,599,447 bytes** with SHA-256 `6d34787da55d3a395fd888c9d4bf5c98d891790b7aaab0a4bda5f87bef2da137`. The ESA `N12E075` tile is **127,650,362 bytes** with SHA-256 `f9269901e07d86c2e180d661d0e8924e3ee57dd589f7433b9874861b3c65a978`. Both exceed GitHub's 100 MiB regular Git file limit. [Google v3 tile](https://storage.googleapis.com/open-buildings-data/v3/polygons_s2_level_6_gzip_no_header/3baf_buildings.csv.gz) · [ESA 2021 v200 tile](https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N12E075_Map.tif) · [GitHub file limits](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github)
- Earlier M6 pilot and repeat runs, portable builds, test reports, venvs, caches, local storage helpers and personal handoff files are excluded. The final M6 baseline is the published experiment input. M6 output from any new run belongs in a new directory.

## Validate and run

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python.exe -m pytest
$env:QT_QPA_PLATFORM = "windows"
.venv\Scripts\python.exe -m pytest tests/test_desktop_foundation.py
.venv\Scripts\python.exe -m urbansim_app --verify-offline source-offline-check.json
.venv\Scripts\python.exe -m urbansim_app
```

The offscreen run skips two tests that need native WebGL. The focused desktop run exercises those cases on the native Windows desktop. The diagnostic opens the actual window, verifies all four layers and Ward 1, runs a short reconciled two-month simulation, and checks the saved M6 scenarios and all 20 pairs. Use a new report path. [Deployment acceptance procedure](M7.5_DEPLOYMENT_ACCEPTANCE.md)

To rerun the full M6 matrix, use the following from the checkout root with the venv Python. The output directory is separate from the archived original. Use `resume=True` only when continuing a new run in its own directory. The tracked compact scenarios in pytest validate behavior but are smaller than the original default-scale experiment.

```python
from urbansim.economy.experiments import run_m6_experiments
from urbansim.economy.model import EconomyConfig

run_m6_experiments(
    seeds=tuple(range(2026, 2031)),
    config=EconomyConfig(),
    output_directory="data/processed/m6/reproduction",
)
```

Check the rerun against the original monthly and paired-difference results and the reconciliation counts. Preserve the original manifest for its recorded execution and checkpoint history. [M6 evaluation and expected counts](M6_EVALUATION.md)

## Verification on December 13, 2026

A new GitHub clone at `1111ff5` contained none of the 56 data files in the manifest. All 56 matched after applying the distribution changes and supplying the original inputs. A new Windows x64 Python 3.13.17 environment installed the dependencies, passed `pip check`, and resolved the pinned constraints to the same versions.

The full Qt offscreen suite passed 210 tests with two native-only skips. The focused native desktop and distribution tests passed all nine after the map readiness wait switched to Qt's event loop. Both the source app and the newly built executable passed the native offline diagnostic. It checked 8 wards, 1,906 roads, 349 land-use polygons, 26,615 building footprints, Ward 1 search, a reconciled two-month simulation, and the 20 original M6 pairs. The executable ran from a separate working directory without Python on PATH and built its map cache on demand. Its 15 bundled M4 and M6 files matched the originals.

Re-aggregating the 20 original checkpoint pairs in a scratch directory reproduced all nine original output files byte for byte. That check reused completed simulation checkpoints. A separate fresh-Windows run remains pending.
