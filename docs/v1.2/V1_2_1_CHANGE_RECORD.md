# UrbanSim v1.2.1 change record

**14 December 2026**

## Temporal navigation

The bottom timeline has Previous, Next, Latest and a keyboard-accessible slider. These controls share the dashboard’s existing month selection. The execution progress bar shows worker progress and the history row shows the selected published month and latest close. Browsing earlier months keeps the selected index when another month publishes. Returning to the latest close resumes following publications. History selection changes the cards, tables, trend and selected-month export together. The chart stops at the selected month and reuses computed points when moving through history.

The worker retains references to immutable closes it has actually published. Selected-month queries read their frozen records, with a small aggregate bank position captured at publication when banking is configured. Entity lookup covers the retained historical relationships, employment, contributions, demand, events and firm stock. Published finance covers representative bank position, deposit counterpart identities, loan positions, tax liabilities, fiscal records and selected-month trade records. Deposit and Ledger balances are current-boundary only. While inspecting an older month, unsupported finance sections explain the gap and live financial commands are disabled. At the newest month, the finance workspace labels a separately selectable published lookup and the current boundary. Cancel drops the live engine and retains published inspections and metrics until Reset or reinitialisation.

The GUI displays rows and metrics already published even when the worker is busy. On-demand details can wait for its event loop or require leaving an in-month pause. No GUI action mutates a historical snapshot. GIS layers keep their fixed vintage, and experiment views keep independent month and scenario controls. There is no production agent-to-geography assignment.

Seeded replay is an independent run from the accepted settings and ordered inputs. A frozen close contains an inspection projection and replay metadata. It lacks the full executable Ledger, scheduler and engine state needed for a faithful branch. M6 checkpoint resume reuses completed pairs, not open simulations. Rewind-and-resume and branching remain unavailable. Existing accounting, scheduler and export contracts are preserved.

## Readability and themes

The shared Qt styles now include editable fields, read-only report text, table views and history controls in both palettes. Captions and inspector values have larger text, tables have more spacing, and chart axes allocate space using measured text widths and the active palette. Dark and light retain the existing visual identity. The local map uses more readable layer labels, search text and legends while preserving compact layout breakpoints and all map interactions.

## Presentation audit

The existing `UrbanSim_Presentation_Material` contained eight root documents and five visual directories. No directory was literally empty. The Illustrations, Maps and Screenshots directories contained only guidance. Several contents still described M4–M7 as planned and explicitly said there was no desktop. The updated package corrects those claims against the official roadmap and source, keeps the useful M2/M3 explanations and existing diagrams, and adds a coherent v1.2/v1.2.1 defence narrative.

The [asset index](../../UrbanSim_Presentation_Material/Diagrams_and_Visuals/ASSET_INDEX.md) identifies the new native captures, the temporal and M4 source-flow diagrams, and a chart generated from the original M6 paired differences. The older compact chart stays labelled as a separate synthetic example. Illustrations intentionally contains guidance and diagram references instead of decorative imagery. The package now contains 32 files across six subdirectories. Thirteen existing presentation files were updated and eight assets or generators were added. No files or folders were moved or removed.

## Files and verification

- Desktop code changed in `main_window.py`, `dashboard_views.py`, `simulation_worker.py`, `finance_panel.py`, `financial_inspection.py`, `theme.py` and `web/map.css` under `src/urbansim_app`.
- Added `tests/test_v121_temporal_navigation.py` for timeline, historical correctness, cancellation, replay, exported month and compact theme/layout coverage.
- Updated the v1.2 plan and closeout and added this record. The presentation package retains its original directory structure and documents source-backed visuals in its asset index.

The v1.2 baseline remains 238 passing tests with two native-only skips, plus native selections of 16/16, 12/12 and 5/5. That baseline is separate from the v1.2.1 test results. The original M4 and M6 files passed all 56 SHA-256 checks in this pass and the 20 original M6 pair checkpoints were revalidated.

The final v1.2.1 Windows offscreen suite passed **240 tests, with zero failures and two skips**, in 213.59 seconds. Both skipped WebEngine cases passed in the native map selection.

The v1.2.1 native map, diagnostics and export selection passed **12/12** in 63.11 s. The native temporal, configuration, finance and experiment selection passed **18/18** in 20.15 s after the shutdown correction. The standalone offline verifier passed with all four visible layers, Ward 1 selection, two reconciled months, four saved scenarios and zero blocked requests in the monitored WebEngine path. This evidence is from the existing Windows installation. The diagnostic reappeared in native pytest and its cause remains unknown.

The temporal test compares the exact frozen projection and reproducibility metadata, along with engine metrics, for an independently replayed seeded close. It verifies preserved state and selected-month export provenance. A selector-only fixture exercises 120 published labels without claiming a 120-month engine run. The suite also checks compact and normal dimensions in both themes. Visual inspection confirmed the trend ends at the selected month and the light finance capture shows the historical scope. The chart refresh and the experiment-worker shutdown signal race were corrected during verification.

The previously measured target-scale acceptance remains three of twelve months at 10,000 individuals. Independent clean Windows deployment and the cause of diagnostic `0x8001010d` remain open.
