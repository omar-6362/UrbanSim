# System architecture — extraction notes

Status: source-inspected preparation material, not Chapter 3 prose. Economic inputs are synthetic; Bengaluru geography is a provisional eight-ward pilot. See `docs/M1_SPECIFICATION.md` for normative contracts and `docs/ROADMAP.md` for milestone status.

## Components and information flow

| Component | Responsibility and important code | Boundary / interaction |
|---|---|---|
| Configuration and entity model | `EconomyConfig`, `EconomyState`, frozen entity/record types in `src/urbansim/economy/model.py` | Values are validated at construction. Individuals, households, firms and optional bank/government/external entities are separate; IDs link them. Monetary fields use integer paise, goods use integer units. |
| Initialization | `initialize_economy`, `InitialEconomy`, `run_namespace`, `stable_id` in `src/urbansim/economy/initialization.py` | Seed and configuration create synthetic persons, households, firms, vacancies, accounts, opening journal and named RNG states. Optional M3 account foundation does not itself create opening money. |
| Engine and subsystems | `MinimalEconomySimulation` in `src/urbansim/economy/simulation.py` composes `labour.py`, `production.py`, `market.py`, `banking.py`, `government.py`, `trade.py`, `metrics.py` | Agents' decisions and interaction rules use state and configuration. Monetary events cross the event/Ledger boundary; geography is not an economic input in the current run. Optional government, banking, external trade, shocks and dynamic pricing require configuration. |
| Scheduling and state coordination | `Scheduler`, `SimulationStage`, `MONTHLY_PIPELINE`, `SubsystemRngs` in `src/urbansim/simulation/scheduler.py`; `StateCell`, `EconomicEventTransaction` in `src/urbansim/simulation/event_transaction.py` | Scheduler fixes timing/order; economic handlers decide content. State preparation is isolated. Atomicity is within one process, one state cell and Ledger, not crash-safe persistence. |
| Accounting | `Ledger`, `Account`, `JournalTransaction`, `JournalEntry` in `src/urbansim/finance/ledger.py`; `round_rupees_to_paise` in `src/urbansim/finance/money.py` | Validated balanced posted entries authorize money movements; pending records do not affect balances. Current balance index is checked against independent journal summation. |
| Geography | `SpatialData`, `EntityLocationReference`, `load_south_study_area` in `src/urbansim/geography/spatial_data.py` | Reads seven preserved M4 inputs. Explicit UUID associations can be registered in memory; normal desktop/simulation initialization does not supply them. No location-driven economic mechanism. |
| Adaptation | `MinimalEconomySimulation._adapt_preferred_units` and `EconomyConfig.adaptive_behavior_enabled`; comparison in `src/urbansim/economy/experiments.py` | Default-off deterministic parameter update at information stage, based on previous month's record. It never directly posts money or selects consumption action. No trained ML model. |
| Experiments | `run_m6_experiments` in `src/urbansim/economy/experiments.py` | Runs controlled paired synthetic arms, validates matching initial state and monthly reconciliation, writes checkpoint CSV/JSON and aggregate outputs. Does not calibrate model to Bengaluru. |
| Native desktop | `MainWindow` in `src/urbansim_app/main_window.py`; `SimulationWorker`, `MonthlySnapshot` in `simulation_worker.py`; views in `dashboard_views.py` | PySide6 GUI owns controls and inspection; a worker advances the same engine and emits immutable month-close projections. UI does not define accounting rules. |
| Offline map | `MapWorkspace` in `src/urbansim_app/map_widget.py`, display conversion/cache in `map_data.py`, inspection in `feature_repository.py` and `feature_bridge.py`, bundled `web/map.js` | MapLibre draws M4 wards, roads, land use and footprints. Map inspection uses source-backed features. No agent-point source or population-density estimate exists. |

The desktop's GIS worker loads prepared geography independently of the simulation worker. The dashboard receives engine-authored monthly metrics, while the map receives M4 display GeoJSON. `MonthlySnapshot` contains economic records but no location join (`src/urbansim_app/simulation_worker.py`). This explains why a configured population is visible in tables but not as map markers; see `docs/V1.1_CLOSEOUT.md`.

## Boundaries to preserve in diagrams and eventual report

- Scheduler determines **when**, not **what**, agents decide (`docs/M1_SPECIFICATION.md`, `src/urbansim/simulation/scheduler.py`).
- Household membership is a relationship, not pooled income or automatic joint ownership (`src/urbansim/economy/model.py`, `docs/M1_SPECIFICATION.md`).
- Optional modules must be labelled as configured capabilities; the default `EconomyConfig` is 100 people, 10 firms, five positions and 12 months (`src/urbansim/economy/model.py`).
- PySide6 and MapLibre are presentation/adapters. GIS and financial IDs are distinct. M5 spatial references do not enter the Ledger (`src/urbansim/geography/spatial_data.py`).

Verification basis: code declarations and call paths above were inspected; no Stage 2 run or performance test was performed.


## Published-history architecture

The simulation worker retains immutable published closes and a compact representative-bank position when configured. The selected month drives metrics, charts and scoped exports. Finance can show retained loan, fiscal, tax and trade records; individual deposit and Ledger balances require a current worker boundary. The GIS worker keeps fixed-vintage source layers independent of economic history. M5/M6 comparisons use their own worker and result sources. [Temporal flow diagram](../11_FIGURES_AND_DIAGRAMS/temporal_navigation.mmd) · [Source record](../../v1.2/V1_2_1_CHANGE_RECORD.md)
