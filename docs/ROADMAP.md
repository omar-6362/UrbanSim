# UrbanSim project roadmap

This document restores the original project-level roadmap and records the current milestone status. The milestone names and order are fixed. Detailed economic and implementation contracts remain in the linked specifications; this roadmap does not replace them.

## Milestones

| Milestone | Status | Purpose |
|---|---|---|
| M0 — Foundation | Completed | Establish the repository, Python development environment, project scope, and working conventions. |
| M1 — Economic specification | Completed | Specify the semi-open economic model, agent autonomy, accounting rules, architecture, and validation contracts. See [M1 specification](M1_SPECIFICATION.md). |
| M2 — Minimal simulation | Completed | Build the deterministic 12-month baseline with initialized individuals, households, firms, markets, scheduler, Ledger, and core metrics. See [M2 minimal economy](M2_MINIMAL_ECONOMY.md) and [M2 event atomicity](M2_EVENT_ATOMICITY.md). |
| M3 — Complete semi-open economy | Completed | Extend the baseline with the documented bank, government, domestic prices, external trade, shocks, and reconciliations. See [M3 specification](M3_SPECIFICATION.md) and [M3 implementation plan](M3_IMPLEMENTATION_PLAN.md). |
| M4 — Bengaluru geospatial integration | Completed | Prepare and load the provisional South study-area geography and expose spatial queries and optional entity-location references. Completion is technical acceptance for the eight-ward pilot; limitations are recorded in [M4 acceptance](M4_ACCEPTANCE.md) and [M4 geography notes](M4_GEOGRAPHY.md). |
| M5 — Adaptive agents / ML | Completed | M5.1 spatial association, M5.2 bounded deterministic adaptation, M5.3 ML NO-GO decision, and M5.4 comparative evaluation are complete. See [M5 plan](M5_PLAN.md) and [M5 evaluation](M5_EVALUATION.md). |
| M6 — Experimentation | Pending | Support controlled scenario runs, comparisons, sensitivity analysis, and clear reporting of uncertainty and outcomes. |
| M7 — Interface and deployment | Pending | Provide a usable interface for configuring, running, comparing, and presenting simulations, with a documented deployment path. |

“Completed” records milestone status, not empirical validation. M4’s study geography is provisional; see its documented source and coverage limitations. M5 closes with a synthetic paired evaluation, not empirical validation. M6 and M7 stay in their original sequence after M5.

## Roadmap authority

The milestone names and order in this file are the original project roadmap. M1 remains authoritative for economic assumptions, architecture boundaries, agent autonomy, accounting, scheduler semantics, and ML governance. M2, M3, and M4 documents define the accepted implementation and limits of those completed increments. The M5 plan adds scope and acceptance criteria for the next milestone without changing those baselines.
