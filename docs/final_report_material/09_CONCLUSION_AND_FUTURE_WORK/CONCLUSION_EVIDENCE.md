# Conclusion evidence map — Chapter 8 preparation

This is a factual claim outline, not final report prose. The original objective in `docs/PROJECT_OVERVIEW.md`, `docs/ROADMAP.md` and `docs/M1_SPECIFICATION.md` is an interpretable, reproducible agent-based urban economic simulation with geospatial context, adaptive behaviour and experimentation. The table maps statements the eventual conclusion can make to evidence and necessary wording.

| Conclusion point | Supported statement and source | Required qualification |
|---|---|---|
| Implemented core | A seeded monthly synthetic economy has autonomous individuals, explicit household relationships, firms, labour/production/market interactions and optional bank, government, trade and shocks (`src/urbansim/economy/`; `04_METHODOLOGY/ECONOMIC_MODEL.md`; E01–E04). | One final good and configured synthetic assumptions; not an empirical Bengaluru economy. |
| Accounting achievement | Monetary postings use integer-paise balanced journals and process-local event atomicity, with independent Ledger/inventory checks (`src/urbansim/finance/ledger.py`; `src/urbansim/simulation/event_transaction.py`; E01, E03, E24). | In-memory, not crash-safe or comprehensive SFC accounting. |
| GIS achievement | Offline desktop presents an eight-ward provisional M4 pilot with roads, land use and building footprints plus source inspection (`docs/M4_ACCEPTANCE.md`; `src/urbansim_app/map_widget.py`; E05, E14, E16, E30). | Boundary legality/rights unresolved for two files; no production agent positions or spatial economic effects. |
| Adaptation achievement | A bounded deterministic preference rule was implemented and compared in one small synthetic 12-month case, generating 15 traceable updates (`docs/M5_EVALUATION.md`; E09–E10). | ML training was deliberately deferred; no general welfare or predictive claim. |
| Experimental evidence | Original M6 archive contains four paired scenarios across five matched seeds, 12 months/arm, 100 individuals/10 firms; the stored monthly rows reconcile (`docs/M6_EVALUATION.md`; `data/processed/m6/default_scale_five_seed/`; E11–E13, E24). | Effects are within-model descriptive differences, not Bengaluru estimates or policy recommendations. Avoid calling 480 repeated output rows independent closes. |
| Desktop demonstration | PySide6/MapLibre app can inspect the offline map, configure and control runs, view engine-authored snapshots and saved M6 comparisons, and export results (`docs/M7.5_DEPLOYMENT_ACCEPTANCE.md`; `docs/V1.1_CLOSEOUT.md`; E15–E18, E30). | Stage 4 screenshots include several empty/pre-run views. Fresh independent Windows acceptance outstanding. |
| Target performance | Recorded constructor time at 10,000 people/500 firms/20 positions was 3.536 s; a complete engine first month was 139.013 s. Native GUI published two reconciled target months (`docs/V1.1_INCREMENT_3.md`; `docs/V1.1_INCREMENT_6.md`; E18, E26). | Different timings/conditions must not be merged. No complete 10,000-person 12/24-month horizon or full-run peak-memory result. |

## What the conclusion cannot establish

- Empirical calibration, real-world predictive accuracy or economic policy effects for Bengaluru.
- A novel scientific algorithm or equivalence to the published planning system with the same UrbanSim name.
- A trained/current ML model, production agent locations, population density, measured building heights or legally certified ward boundaries.
- A complete target-scale 12/24-month acceptance run, fresh-Windows deployment or absolute packet-level offline operation.

The defensible overall conclusion is that this repository demonstrates a **tested, documented integration** of a synthetic agent economy, accounting controls, provisional GIS context, controlled experiments and a native desktop interface. The open items delimit its applicability; they do not erase the recorded engineering result.
