# Evidence register â€” Stage 1

The E01–E20 table is a Stage 1 snapshot; later rows and the **Stage 6 canonical status index** below supersede resolved interim statements. No Stage 6 tests or experiments were run. `Verified` means a stated claim was cross-checked against source or an original artifact, `Partially verified` means only a specified part was checked, `Documented only` means a historical run statement was inspected but not repeated, `Unverified` lacks necessary evidence, and `Proposed` is future work.

| ID | Description and exact source path | Milestone | Establishes | Does not establish | Status |
|---|---|---|---|---|---|
| E01 | `docs/M1_SPECIFICATION.md`; `src/urbansim/finance/ledger.py`; `tests/test_ledger.py` | M1â€“M3 | Intended integer-paise, balanced, atomic journal contract with implementation/tests | Empirical financial realism | Partial; M1 read, code/test selected |
| E02 | `docs/M2_MINIMAL_ECONOMY.md`; `src/urbansim/economy/initialization.py`; `tests/test_economy.py`; `tests/test_scheduler.py` | M2 | Seeded initialization and deterministic monthly simulation are implemented/tested | All scale/seed combinations or empirical calibration | Partial |
| E03 | `docs/M2_EVENT_ATOMICITY.md`; `src/urbansim/simulation/event_transaction.py`; `tests/test_event_transaction.py` | M2 | Event transaction boundary and rollback/invariant test targets | Database durability or external distributed transactions | Partial |
| E04 | `docs/M3_SPECIFICATION.md`; `src/urbansim/economy/labour.py`; `src/urbansim/economy/production.py`; `src/urbansim/economy/market.py`; `src/urbansim/economy/banking.py`; `src/urbansim/economy/government.py`; `src/urbansim/economy/trade.py`; `tests/test_m3_integration.py` | M3 | Configured subsystem mechanisms and cross-system test coverage | Real-world Bengaluru causal effects or comprehensive goods markets | Partial |
| E05 | `docs/M4_ACCEPTANCE.md`; `src/urbansim/geography/spatial_data.py`; `tests/test_spatial_integration.py` | M4 | Provisional eight-ward loader and queries; recorded 8 wards, 1,906 roads, 6,340 topology edges, 12,181 routing arcs, 26,615 footprints, 349 land-use polygons, 8 indicator rows; closure record says 168 tests passed | Legal boundary certification, route costs, building occupancy or runtime agent positions | Recorded counts, code path checked |
| E06 | `docs/M4_GEOGRAPHY.md`; `M4_GIS_Audit/spatial_integration_2026-12-10/integration_readiness_report.md`; `M4_GIS_Audit/study_area_2026-12-10/operational_study_area.geojson` | M4 | Declared EPSG:32643 processing, prepared pilot data and source/coverage limitations | Confirmed ward legal revision, ground truth or universal coverage | Partial |
| E07 | `docs/REPRODUCIBILITY.md`; `data/distribution-v1.json`; `Scripts/verify_project_data.py` | M4/M6 distribution | Manifest enumerates seven original M4 and 49 original M6 files with byte counts and SHA-256 | Third-party grant for ward boundary and indicator redistribution; independent external checkout in this audit | Partial; manifest inspected, verifier not rerun |
| E08 | `docs/M5_PLAN.md`; `src/urbansim/geography/spatial_data.py`; `tests/test_spatial_integration.py` | M5.1 | Explicit UUID-to-spatial-reference association API; validation is tested | Automatic or persisted assignments for desktop agents | Partial |
| E09 | `docs/M5_EVALUATION.md`; `tests/test_m52_adaptation.py`; `tests/test_m54_comparative_evaluation.py` | M5.2/M5.4 | Matched 8-individual/2-firm, seed-2026, 12-month synthetic comparison; 15 one-unit downward updates; trajectories diverge from month 2; Ledger/inventory reconciled in both arms | General welfare gain, multi-seed robustness or fitted ML | Recorded |
| E10 | `docs/M5_PLAN.md` (M5.3 decision); `src/urbansim/economy/simulation.py` | M5.3 | Explicit ML NO-GO; implemented adaptation uses a bounded deterministic rule | A trained ML model in current runtime | Verified against code selection |
| E11 | `docs/M6_EVALUATION.md`; `data/processed/m6/default_scale_five_seed/m6_manifest.json`; `src/urbansim/economy/experiments.py` | M6 | Four paired synthetic experiments, five matched seeds 2026â€“2030, 20 pairs, 12 months/arm at 100 individuals, 10 firms, 5 positions/firm; eight checkpoints reused, 12 pairs newly executed | 10,000-person 24-month performance or policy effects | Verified source/report agreement; matrix not rerun |
| E12 | `data/processed/m6/default_scale_five_seed/m6_report.md`; `m6_per_seed_paired_differences.csv`; `docs/M6_EVALUATION.md` | M6 results | Mean intervention-minus-baseline desired demand +180.6 units, production âˆ’529.8 units, affordable demand under financial stress âˆ’8.8 units, wage tax assessed +4,846,000 paise; exact per-seed ranges in report | Causal claims beyond controlled model configuration, welfare or Bengaluru estimates | Four key rows independently recomputed in Stage 3; see E24 |
| E13 | `docs/M6_EVALUATION.md`; `data/processed/m6/default_scale_five_seed/m6_manifest.json`; `data/processed/m6/default_scale_five_seed/m6_descriptive_summary.csv`; `tests/test_m61_experimental_runner.py` | M6 integrity | Recorded 480 arm-month rows, 6,480 monthly paired-difference rows, 400 per-seed metric rows, zero failed/rejected events and all monthly reconciliations; recorded full suite 192 passed | A Stage 1 test rerun | Original CSV counts and integrity fields checked in Stage 3; suite result Documented only |
| E14 | `docs/M7.1_SETUP.md`; `docs/M7.2_GEOGRAPHY.md`; `docs/M7.3_GEOGRAPHIC_INTERACTION.md`; `src/urbansim_app/map_widget.py`; `src/urbansim_app/map_data.py`; `src/urbansim_app/feature_repository.py`; `src/urbansim_app/web/map.js` | M7 GIS desktop | Offline MapLibre integration and four prepared GIS layers with map inspection | Agent point layer or complete offline OS traffic isolation | Partial |
| E15 | `docs/M7.4_SIMULATION_DASHBOARD.md`; `docs/M7.5_DESKTOP_GUIDE.md`; `src/urbansim_app/simulation_worker.py`; `src/urbansim_app/dashboard_views.py`; `src/urbansim_app/exports.py`; `tests/test_m74_simulation_dashboard.py`; `tests/test_m75_exports.py` | M7 desktop | Worker, dashboard, saved M6 comparison and CSV/JSON export paths | Full target-horizon GUI validation | Partial |
| E16 | `docs/M7.5_DEPLOYMENT_ACCEPTANCE.md`; `Scripts/Build-UrbanSimWindows.ps1` | M7 deployment | Recorded host-isolated Windows portable check: 4,157 copied files SHA-matched; map loaded 8/1,906/349/26,615 features; two-month 12-person/10-firm GUI run reconciled | Fresh separate Windows machine or packet-level absence of all network traffic | Recorded |
| E17 | `docs/V1.1_INCREMENT_3.md`; `docs/V1.1_INCREMENT_5.md`; `tests/test_desktop_foundation.py` | v1.1 performance/controls | Recorded initialization and worker control improvements with focused tests | Complete 24-month target runtime | Recorded |
| E18 | `docs/V1.1_INCREMENT_6.md`; `docs/V1.1_CLOSEOUT.md` | v1.1 target | Recorded complete first-month timings: 1.191 s (100), 4.388 s (1,000), 74.305 s (5,000), 139.013 s (10,000), 500 firms and 20 positions/firm, seed 2026, government off. Native target GUI published two months of a 12-month configuration at 230.2 s and 485.8 s from Start; both reconciled. Recorded offscreen suite: 215 passed, two skipped; 20 native desktop checks passed. | Full 12/24-month completion; same-host baseline speedup ratio; general hardware benchmark | Recorded; benchmark logs not rerun |
| E19 | `docs/V1.1_CLOSEOUT.md`; `src/urbansim/geography/spatial_data.py`; `src/urbansim_app/map_widget.py`; `tests/test_spatial_integration.py` | v1.1 map coverage | Recorded zero assigned positions in production workflow at 10,000 individuals, 2,500 households, 500 firms; map explains unavailable agent locations | Population density or geographically accurate agent markers | Partial; closeout/native test record inspected |
| E20 | `pyproject.toml`; `constraints-windows-py313.txt`; `docs/REPRODUCIBILITY.md`; `src/urbansim_app/web/vendor/NOTICE.md` | Setup and licensing | Python >=3.13,<3.14, desktop/map extras and constrained Windows dependencies; bundled asset notices and setup commands | Fresh independent install in this Stage 1 audit | Verified metadata; execution pending |

## Claim boundaries and cautions

- The M6 default configuration is 100 people, 10 firms and five positions per firm. v1.1's 10,000/500/20 configuration is a performance target, not the M6 experimental scale.
- The desktop GDP card is a nominal single-final-good output estimate, not comprehensive real-world GDP. Its exact calculation is in `src/urbansim_app/dashboard_views.py:nominal_output_paise` and E21 below.
- `README.md` presents ML as integrated. The implemented M5 pilot is rule-based, and M5.3 records a NO-GO for fitting ML. Quote current code/evaluation, not the aspirational README wording.
- The operational ward GeoJSON and indicator CSV are distributed with unresolved third-party terms; `docs/REPRODUCIBILITY.md` records this. The provisional ward geometry is not a legally certified boundary.
- The presentation asset index now includes native v1.2.1 captures and a chart derived from original M6 results. The separate compact chart remains a synthetic demonstration.

## Stage 3 evidence additions and corrections

| ID | Description and exact source path | Milestone | Establishes | Does not establish | Verification status |
|---|---|---|---|---|---|
| E21 | `src/urbansim_app/dashboard_views.py:nominal_output_paise`; `src/urbansim/economy/metrics.py:build_monthly_metrics`; `docs/V1.1_INCREMENT_2.md` | M7/v1.1 GDP card | Sum of firm production units × single market nominal price, or unavailable if market count != 1; cumulative sum through selected month | Comprehensive or real GDP | Source inspected Stage 3 |
| E22 | `src/urbansim/economy/banking.py:bank_position`, `plan_firm_loan`; `src/urbansim/economy/accounting_contracts.py`; `tests/test_banking.py` | M3 bank | Simplified assets/deposits solvency and reserve-ratio safeguard; loan origination checks | Regulatory capital or stress liquidity | Source inspected, tests not rerun |
| E23 | `M4_GIS_Audit/technical_2026-12-10/technical_validation_results.json`; `M4_GIS_Audit/technical_2026-12-10/m4_repair_method_decision_2026-12-10.md`; `M4_GIS_Audit/technical_2026-12-10/technical_acceptance_assessment_2026-12-10.md`; `M4_GIS_Audit/study_area_2026-12-10/study_area_selection_report.md` | M4 repair | Original 369/13 invalid; separate derived 369 valid; seven displacement/perimeter flags plus South 42 structural flag; eight excluded before pilot selection | Official/legal boundary intent | Original audit artifacts inspected Stage 3 |
| E24 | `data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv`; `data/processed/m6/default_scale_five_seed/m6_monthly_paired_differences.csv`; original four scenario monthly CSVs in that folder; `docs/M6_EVALUATION.md` | M6 results | Stage 3 read-only recomputation of four five-seed means/ranges, 400 per-seed/6,480 monthly differences/480 arm-month rows and zero stored reconciliation/failure exceptions | Independent rerun of all original pairs | Independently recalculated/counted Stage 3 |
| E25 | `tests/test_m61_experimental_runner.py`; `src/urbansim/economy/experiments.py`; `data/processed/m6/default_scale_five_seed/m6_manifest.json` | M6 replay distinction | Compact tests assert byte-identical repeat files and resume aggregation; archived manifest is 100 people/10 firms | Byte-identical full original archive replay | Source/test/manifest inspected Stage 3 |
| E26 | `docs/V1.1_INCREMENT_3.md`; `docs/V1.1_INCREMENT_5.md`; `docs/V1.1_INCREMENT_6.md`; `docs/M7.5_DESKTOP_GUIDE.md` | v1.1/M7 performance | Separately conditioned initialization, first-month engine, GUI-publication and default 12-month historical timings | Common-hardware target speedup or complete target horizon | Recorded; no Stage 3 benchmark |
| E27 | `pyproject.toml`; `constraints-windows-py313.txt`; `docs/REPRODUCIBILITY.md`; `docs/M7.5_DEPLOYMENT_ACCEPTANCE.md`; `Scripts/Build-UrbanSimWindows.ps1` | Requirements | Declared Python/dependencies, documented 64-bit Windows host and host-isolated one-folder check | Minimum CPU/RAM/GPU or fresh-install acceptance | Source and records inspected Stage 3 |

The requested “115-test M2 acceptance target/outcome” was not located in inspected repository records; keep it unverified. Historical M3 package material and M4 closure both report 168 passing tests but refer to distinct contexts. See `docs/final_report_material/07_RESULTS_AND_ANALYSIS/VALIDATION_RESULTS.md`.

## Stage 4 evidence additions

| ID | Description and exact source path | Establishes | Does not establish | Status |
|---|---|---|---|---|
| E28 | `03_LITERATURE_SURVEY/VERIFIED_REFERENCES.md`; `03_LITERATURE_SURVEY/LITERATURE_SYNTHESIS.md` | Eleven bibliographically checked academic/technical sources and thematic positioning against implemented modules | Empirical validation or that cited mechanisms are all implemented | Publisher/journal abstracts and accessible sections checked 14 December 2026; R05 remains partial and excluded |
| E29 | `11_FIGURES_AND_DIAGRAMS/experimental_charts/m6_paired_effects.svg`; `build_m6_chart.py`; `data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv` | Four displayed paired metrics come from the original five-seed M6 CSV, with separate units/scales | New experiment or independent M6 replay | Script executed read-only against archive 14 December 2026 |
| E30 | `11_FIGURES_AND_DIAGRAMS/application_screenshots/{02_configuration.png,03_infrastructure_loaded.png,04_experiments.png,05_agents_households.png}` | Actual current native Windows interface views, including loaded infrastructure and saved M6 results | Map rendering, selected ward, completed run, populated agents or full-horizon performance | Captured and visually inspected 14 December 2026, HEAD `2f0e366`; no simulation started |
| E31 | Seven `.mmd` sources in `11_FIGURES_AND_DIAGRAMS/`; `figure_index.md` | Editable technical diagrams and traceable intended captions/source boundaries | Successful rendering or visual legibility | Static source inspection only; renderer unavailable |

The embedded MapLibre view rendered white under Qt's `QWidget.grab()` capture; that image was excluded. A separate screen-grab attempt captured another foreground window and its temporary files were removed. This describes Stage 4. The subsequent v1.2.1 map capture is indexed as F13.

## Stage 5 evidence and claim maps

| ID | Preparation path | Principal source cross-check | Safe use / boundary | Status |
|---|---|---|---|---|
| E32 | `08_ADVANTAGES_AND_LIMITATIONS/ADVANTAGES.md` | E01–E30; `src/urbansim/`; `src/urbansim_app/`; `docs/V1.1_CLOSEOUT.md` | Ten demonstrated engineering capabilities with individual evidence and qualification; no accuracy or generic scalability claim | Source/record cross-check, no new run |
| E33 | `08_ADVANTAGES_AND_LIMITATIONS/LIMITATIONS.md` | `docs/M1_SPECIFICATION.md`; `docs/M4_GEOGRAPHY.md`; `docs/M5_PLAN.md`; `docs/M6_EVALUATION.md`; `docs/V1.1_INCREMENT_6.md`; `docs/M7.5_DEPLOYMENT_ACCEPTANCE.md` | Design choices, implementation/data gaps and validation gaps kept distinct; consequences and possible responses identified | Source/record cross-check, no new run |
| E34 | `09_CONCLUSION_AND_FUTURE_WORK/CONCLUSION_EVIDENCE.md` | E01–E30 and `07_RESULTS_AND_ANALYSIS/` | Supports a bounded engineering integration conclusion, not empirical city prediction | Evidence map only |
| E35 | `09_CONCLUSION_AND_FUTURE_WORK/FUTURE_WORK.md`; `PROJECT_POSITIONING.md` | M5.3 NO-GO, M4 provenance, v1.1 closeout, Stage 4 literature synthesis | Ordered proposals with dependencies and claims of novelty explicitly excluded | Proposals, not delivered features |

## Stage 6 sample-reference addition

| ID | Source | Claim | Boundary | Status |
|---|---|---|---|---|
| E36 | `docs/Major project phase 2 report.pdf` | Sample report structure | 54-page supplied example has the same eight top-level chapters, front matter, lists, numbered subsections and references | Current binding institutional rules or any UrbanSim technical fact | Verified by text extraction and representative page images in Stage 6; structural use only |

## Stage 6 canonical status index

This index is authoritative when an earlier row says “partial”, “recorded” or “pending”. The qualification in each E row still applies. It does not turn a historical test into a new run.

| Status | Evidence IDs and scope |
|---|---|
| **Verified** | E10 (M5 ML decision/code), E12 (four named original M6 mean/range rows only), E20 (dependency metadata only), E21–E24 (inspected source/archived artifacts), E28 (eleven bibliographic records excluding R05), E29 (actual original-CSV SVG), E30 (four genuine current-app captures), E31 (seven diagram source files exist and were statically inspected), E32–E34 (preparation claim maps, not project validation), E36 (sample structure only). |
| **Partially verified** | E01–E08 (specified contracts/code/data paths, with historical tests not rerun), E11 (M6 source/manifest agreement), E13 (original row counts and integrity fields checked; historical suite not rerun), E14–E15 (desktop code and selected acceptance), E19 (no production locations established by code/closeout), E25 (compact replay test source only), E27 (requirements and host record). |
| **Documented only** | E09 (small M5 comparison outcome), E16–E18 (host deployment, desktop performance and target GUI observations), E26 (cross-condition historical timing consolidation). Their source records were read, not reproduced in Stage 6. |
| **Unverified** | Historical M2 115-test figure; complete target 12/24-month GUI horizon; fresh independent Windows acceptance; empirical calibration/forecasting; legal certification and unrestricted reuse of two M4 files; rendered Mermaid appearance. These are explicit absent claims, not evidence IDs. |
| **Proposed** | E35 future-work priorities; missing map/populated-run visuals in `11_FIGURES_AND_DIAGRAMS/figure_index.md`. |

Stage 6 path audit: 13 indexed figure/chart/source paths exist (seven Mermaid, one SVG, its script and four PNGs). Strict literal repository paths quoted in preparation documents resolved; the only non-path match was a documented script command with `-IncludeLocalGis`. The 54-page sample exists at `docs/Major project phase 2 report.pdf` and was inspected for structure only. R05 remains excluded from the eleven verified references.


## Current-release evidence

| ID | Source | Supports | Boundary |
|---|---|---|---|
| E37 | [Final capability audit](../v1.2/FINAL_CAPABILITY_COMPLETION.md) | v1.2 integration and 16 adequate / 11 partial / 5 inaccessible | Desktop grades, not empirical quality |
| E38 | [v1.2.1 change record](../v1.2/V1_2_1_CHANGE_RECORD.md) | 240/0/2, native 18/12, offline smoke, seeded close replay, 56 hashes, 20 checkpoints | Same-host verification |
| E39 | [v1.2 closeout](../v1.2/V1_2_CLOSEOUT.md) | Three reconciled map-enabled target closes | Full horizon unverified |
| E40 | [Presentation asset index](../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/ASSET_INDEX.md) | F13–F15 native images and original-data chart provenance | Compact display run, fixed source geography |
