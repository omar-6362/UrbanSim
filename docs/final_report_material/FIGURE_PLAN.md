# Figure and diagram plan â€” Stage 1

Figures are candidates, not fabricated assets. For each eventual image record source commit, creator, software, date, input/configuration and an accurate caption. Existing presentation diagrams are historical and need status review before reuse.

| Proposed figure | Existing asset or source path | Disposition | Required accuracy check / caption boundary |
|---|---|---|---|
| Overall system architecture | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/architecture.mmd`; `src/urbansim/`; `src/urbansim_app/` | Modify later | Old diagram marks GIS/ML future; update M4/M7 modules, keep ML deferred. |
| Entity and household relationships | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/entities.mmd`; `src/urbansim/economy/model.py` | Modify later | Distinguish individual autonomy, household association and separate ownership. |
| Initialization and monthly scheduler workflow | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/lifecycle.mmd`; `src/urbansim/economy/initialization.py`; `src/urbansim/simulation/scheduler.py` | Modify later | Show actual phase/event order and safe checkpoints; no invented timing. |
| Economic subsystem interactions | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/money_flows.mmd`, `government.mmd`, `banking.mmd`, `trade_and_settlement.mmd`; `src/urbansim/economy/` | Reuse selectively after review | Identify single final good, physical versus monetary units and optional modules. |
| Double-entry journal and atomic posting | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/ledger.mmd`; `src/urbansim/finance/ledger.py`; `src/urbansim/simulation/event_transaction.py` | Modify later | Show balanced immutable entries, paise and transaction boundary, not durable database commit. |
| M4 geospatial processing pipeline | `docs/M4_GEOGRAPHY.md`; `M4_GIS_Audit/spatial_integration_2026-12-10/integration_readiness_report.md`; `M4_GIS_Audit/study_area_2026-12-10/operational_study_area.geojson` | Create later | Source -> clipping/projection -> prepared layers/graphs -> loader. Label EPSG:32643 and provisional boundary. |
| Eight-ward map/coverage | `M4_GIS_Audit/study_area_2026-12-10/operational_study_area.geojson`; `src/urbansim_app/web/map.js` | Create later from real data/app | Show ward IDs and layer provenance; never imply legally certified boundaries, population density or agent positions. |
| Bounded agent adaptation | `docs/M5_PLAN.md`; `src/urbansim/economy/simulation.py`; `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Diagrams/shock_channels.mmd` | Create later | Prior demand -> bound check -> parameter update -> later decision; rule-based, no trained ML. |
| M6 paired experiment workflow | `src/urbansim/economy/experiments.py`; `data/processed/m6/default_scale_five_seed/m6_manifest.json` | Create later | Four treatments, matched seeds 2026â€“2030, 12 months/arm, checkpoints and descriptive differences. |
| M6 outcome plots | `data/processed/m6/default_scale_five_seed/{m6_per_seed_paired_differences.csv,m6_monthly_paired_differences.csv}` | Create later from original output | Use actual five-seed values/ranges and units; avoid compact test chart as substitute. |
| Legacy compact simulation chart | `UrbanSim_Presentation_Material/Diagrams_and_Visuals/Charts/compact_demo_metrics.png`; `compact_demo_metrics.csv` | Reuse only if clearly qualified | Historical compact demo, not default-scale M6 or target-scale v1.1. |
| Desktop map, agents/households, configuration, experiments and infrastructure views | `src/urbansim_app/main_window.py`; `src/urbansim_app/dashboard_views.py`; `src/urbansim_app/map_widget.py` | Capture later | Real native Windows screenshots with theme, window size, commit and data/run state. This Stage 1 assessment was superseded by the native captures in F13–F15. |
| v1.1 performance chart | `docs/V1.1_INCREMENT_6.md` | Create later | Plot exact recorded first-month timings for 100/1,000/5,000/10,000 under stated 500-firm seed-2026 condition; distinguish complete engine month from GUI delivery. |

`UrbanSim_Presentation_Material/Diagrams_and_Visuals/Screenshots/README.md` says no GUI exists; that reflects its older creation date, not current code. Do not reuse it as evidence of current desktop absence. No screenshot was created in Stage 1.

## Stage 2 methodology diagrams

Editable Mermaid sources now exist under `docs/final_report_material/11_FIGURES_AND_DIAGRAMS/`: `system_architecture.mmd`, `monthly_lifecycle.mmd`, `economic_interactions.mmd`, `accounting_flow.mmd`, `geospatial_pipeline.mmd`, `adaptive_rule.mmd`, and `experimental_workflow.mmd`. They were mapped to current source in `docs/final_report_material/04_METHODOLOGY/METHODOLOGY_SOURCE_MAP.md`. They are proposed report figures; rendered appearance and final caption/layout have not been reviewed. The spatial diagram explicitly labels zero production agent assignments and provisional/optional inputs, and the adaptation diagram labels ML as deferred. Native GUI screenshots and numerical M6 plots remain to be created from real evidence in later stages.

Stage 3 static check: all seven sources start with `flowchart`, have balanced square brackets and parentheses, and their labels/edge directions were reviewed against the current Stage 2 source map. A Mermaid renderer was unavailable in this workspace (`mmdc` absent); **successful rendering and visual legibility remain unverified**. No diagram is labelled a finished report image yet.

## Stage 3 evidence-based figure priorities

| Future figure | Source to use | Required caption/condition |
|---|---|---|
| M4 source/repair/selection flow | `M4_GIS_Audit/technical_2026-12-10/technical_validation_results.json`; `M4_GIS_Audit/technical_2026-12-10/m4_repair_method_decision_2026-12-10.md`; `M4_GIS_Audit/study_area_2026-12-10/study_area_selection_report.md` | Original 369/13 invalid, separately derived provisional 369 valid, eight review exclusions, eight selected pilot wards; no legal certification. |
| M6 paired-effect chart | `data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv` | Five seeds 2026–2030, 100 people/10 firms/5 positions, 12 months per arm; original units and per-seed spread. Do not substitute compact demo chart. |
| v1.1 initialization/first-month chart | `docs/V1.1_INCREMENT_3.md`; `docs/V1.1_INCREMENT_6.md` | Separate initialization and engine-first-month series; 500 firms/20 positions, seed 2026; no GUI/full-run duration inference. |
| Native desktop screenshots | Real `src/urbansim_app/main_window.py` application under native Windows; `docs/V1.1_CLOSEOUT.md` | Capture actual window, theme, resolution, configuration, month/selected data and software revision; no fictional agent markers/density. |
| Default versus target performance table | `docs/M7.5_DESKTOP_GUIDE.md`; `docs/V1.1_INCREMENT_6.md` | Default 100-person full 12-month result versus target 10,000-person two-month partial result; differing settings/host loads marked. |

No screenshot or chart was created in Stage 3. Mermaid rendering and visual review remain pending; static syntax checks do not certify a report-ready figure.

## Stage 4 asset status

`11_FIGURES_AND_DIAGRAMS/figure_index.md` is now the authoritative proposed caption/path/provenance inventory. F08 is an SVG plotted directly from the original M6 per-seed CSV by a reproducible read-only script. F09–F12 are current native Windows screenshots with their actual state qualified in the index. The seven Stage 2 Mermaid sources remain editable and statically reviewed, but none was rendered or visually checked because Mermaid CLI is unavailable. The attempted Qt capture of the map produced a white WebEngine area and is not retained as evidence. Priorities remaining: direct desktop map/selection/layer screenshots, populated run and export views if available, rendered diagrams, and optional M4/M5/performance figures from precisely qualified existing records.

## Stage 5 figure implications

No new figures were needed for the Chapter 7–8 preparation matrices. When drafting, use existing F01–F12 only for the specific claims their captions support. The M6 chart is synthetic model output; the Infrastructure screenshot is source coverage, not empirical population evidence. A future limitations table may cite `08_ADVANTAGES_AND_LIMITATIONS/LIMITATIONS.md` directly without a graphic. Avoid a forecast, population-density, agent-location or full-horizon performance visual until the underlying evidence exists.

## Stage 6 figure audit

The 13 indexed artifact paths were checked for existence: seven Mermaid sources (F01–F07), F08 SVG and its rebuild script, and four PNG screenshots (F09–F12). F01–F07 remain **source only**; no renderer or visual legibility verification occurred. F08 is derived from the original archived M6 per-seed CSV, not a compact replacement. Missing map/layers/ward/extrusion and populated timeline/export visuals stay **Proposed** in `OUTSTANDING_EVIDENCE.md`. No Stage 6 image was created. The supplied 54-page sample confirms a list-of-figures/list-of-tables structure, but its subject-matter figures are not reused.


## Current figure selection

Use F13–F15 for current desktop evidence and F09–F12 only as qualified historical captures. F08 remains the report's original-data M6 plot. F16 explains published navigation and is editable source. Rendering and layout of Mermaid figures selected for the final document remain submission checks. [Figure index](11_FIGURES_AND_DIAGRAMS/figure_index.md)
