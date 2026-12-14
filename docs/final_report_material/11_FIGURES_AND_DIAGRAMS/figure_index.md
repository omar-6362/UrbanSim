# Figure index — Stage 4

Status is part of the evidence. All native captures below came from the current Windows app on 14 December 2026, dark theme, 1800 × 960 window, source HEAD `2f0e366`, no simulation started. They are genuine interface captures, not evidence of a completed run. The original `.mmd` files remain editable in this directory. No Mermaid renderer was available; none of the seven diagrams has been visually render-verified.

| ID | Proposed caption | Asset | Evidence source and demonstrated point | Qualification / report chapter |
|---|---|---|---|---|
| F01 | UrbanSim architecture and boundaries | `system_architecture.mmd` | Stage 2 source map, engine/app modules; component separation | Mermaid source only; render pending. Ch. 3. |
| F02 | Deterministic monthly lifecycle | `monthly_lifecycle.mmd` | `src/urbansim/simulation/scheduler.py`; event order | Source only; render pending. Ch. 3. |
| F03 | Economic agent interactions | `economic_interactions.mmd` | Economy modules; modelled interactions | Source only; schematic. Ch. 3. |
| F04 | Atomic journal and state boundary | `accounting_flow.mmd` | Ledger and event transaction modules | Source only; process-local, not crash-safe. Ch. 3. |
| F05 | M4 geographic processing and pilot | `geospatial_pipeline.mmd` | M4 audit and spatial loader | Source only; provisional wards and no assigned production agents. Ch. 3. |
| F06 | Bounded rule-based parameter update | `adaptive_rule.mmd` | M5 plan/evaluation and simulation code | Source only; no fitted ML. Ch. 3. |
| F07 | Matched-seed M6 experiment workflow | `experimental_workflow.mmd` | `experiments.py` and original M6 manifest | Source only; synthetic runs. Ch. 3. |
| F08 | Original M6 paired differences by seed | `experimental_charts/m6_paired_effects.svg` | `data/processed/m6/default_scale_five_seed/m6_per_seed_paired_differences.csv`; generated with `experimental_charts/build_m6_chart.py` | Four separate horizontal scales, five seeds 2026–2030, 100 individuals/10 firms/5 positions, 12 months/arm; synthetic intervention-minus-baseline values, units in panels. Ch. 5. |
| F09 | Desktop configuration controls | `application_screenshots/02_configuration.png` | Native `MainWindow` capture; default setup values and scrollable controls | Lower controls continue below viewport; no run started. Ch. 4–5. |
| F10 | Loaded M4 infrastructure coverage | `application_screenshots/03_infrastructure_loaded.png` | Native `InfrastructurePanel` after local records loaded | Provisional geometry; no population or agent density. Ch. 4–5. |
| F11 | Saved original M6 experiments view | `application_screenshots/04_experiments.png` | Native `ExperimentDashboard` reading saved M6 data | Saved synthetic results, no new simulation. Ch. 5. |
| F12 | Agents and households empty state | `application_screenshots/05_agents_households.png` | Native UI before initialization | Demonstrates layout and honest empty state, not populated agent data. Ch. 4–5. |

## Still needed for final report

- F13 supplies the native four-layer map and selected ward. An extrusion-specific capture remains optional.
- Populated timeline/economic dashboard/agents views and export interaction. These require an explicitly identified genuine run or recorded state; none was started for Stage 4.
- Render and visually check all seven `.mmd` files with Mermaid CLI or a trusted local renderer. Existing static checks do not establish rendering quality.
- M4 map coverage figure, M5 adaptation comparison figure and v1.1 performance plot are candidates; cite exact source records and conditions when produced. Do not infer population density or agent placement from footprints.

Capture procedure: install documented dependencies, run `python -m urbansim_app`, wait for the offline map to finish loading, capture with the Windows screenshot tool, and record revision, theme, resolution, selected layers/ward and run configuration/month in each caption. Do not change source data or enable a simulation solely for a decorative image.


## Current release figures

| ID | Caption and source | Scope |
|---|---|---|
| F13 | [Native offline M4 map](../../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/Screenshots/offline_map_dark.png), four layers, Ward 1 selected | Fixed source vintage. Provisional wards, OSM and Google Open Buildings attribution. |
| F14 | [Historical dashboard in dark mode](../../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/Screenshots/historical_month_dark.png), selected month 2 and latest close 3 | Trend ends at the selected close. |
| F15 | [Published banking in light mode](../../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/Screenshots/historical_bank_light.png), selected month 2 | Aggregate published position, separate from live Ledger balances. |
| F16 | [Published-history flow](temporal_navigation.mmd) | Editable Mermaid source. Render before submission. |

F14–F15 use seed 2026, 24 people, four firms, three positions per firm, three months, representative banking and a 5% wage tax. See the [native capture recipe](../../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/Screenshots/README.md).
