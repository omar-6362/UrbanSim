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
| M6 — Experimentation | Completed | Four synthetic paired experiments at default scale, five seeds, and 12 months per arm; checkpoint resumption, aggregate checks, and full test suite complete. See [M6 plan](M6_PLAN.md) and [M6 evaluation](M6_EVALUATION.md). |
| M7 — Functional simulation dashboard | Implemented and host-verified | Build a college-project dashboard for simulation configuration and execution, economic and spatial metrics, experiment visualisation, and a simple documented deployment. |

“Completed” records milestone status, not empirical validation. M4’s study geography is provisional; see its documented source and coverage limitations. M5 and M6 close with synthetic evaluations, not empirical validation. M7 follows M6 in the original sequence.

M7.1–M7.4 deliver the desktop shell, offline map, geographic inspection, simulation dashboard, and saved M6 comparisons. M7.5 adds exports and a portable Windows build. Fresh-Windows acceptance and system-level network verification remain open. See the [desktop guide](M7.5_DESKTOP_GUIDE.md) and [deployment acceptance report](M7.5_DEPLOYMENT_ACCEPTANCE.md).

## M7 preparation

1. Continue with the existing PySide6 desktop application and inspect the simulation APIs before wiring configuration or execution. Keep simulation and interface responsibilities separate.
2. Provide configuration controls for population, firms, seed, and run length using supported model settings; validate inputs before a run.
3. Allow a user to start a simulation and view basic progress and completion status.
4. Present existing economic metrics as simple tables and charts, with spatial views limited to the currently supported M4 geography and available spatial indicators.
5. Let users compare saved experiment outcomes and visualise paired differences without implying empirical or causal conclusions.
6. Document local setup and one straightforward deployment path suitable for a college demonstration.

Keep the dashboard as a thin interface over the existing simulation and metric APIs. Avoid production infrastructure, authentication systems, distributed workers, new economic mechanisms, and complex GIS processing unless a later approved scope requires them.

## v1.1 desktop refinement

UrbanSim v1.1 desktop refinement is recorded separately in the [v1.1 closeout](V1.1_CLOSEOUT.md). Verification covers two completed months at the 10,000-person target, dashboard publication and native desktop workflows. Full target-horizon timing and agent map assignments remain open limitations.

## Roadmap authority

The milestone names and order in this file are the original project roadmap. M1 remains authoritative for economic assumptions, architecture boundaries, agent autonomy, accounting, scheduler semantics, and ML governance. M2, M3, and M4 documents define the accepted implementation and limits of those completed increments. The M5 plan adds scope and acceptance criteria for the next milestone without changing those baselines.
