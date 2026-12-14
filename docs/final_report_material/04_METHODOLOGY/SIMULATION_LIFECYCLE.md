# Simulation lifecycle — extraction notes

## Initialization

`EconomyConfig.__post_init__` validates positive counts, integer paise, wage/price/preference bounds and a timezone-aware first-of-month start (`src/urbansim/economy/model.py`). `initialize_economy()` uses `uuid5` IDs under a seed-derived namespace and a named `initial_population` RNG stream to create a single product, individuals, household memberships, firms/vacancies, accounts, balanced opening entries and initial RNG state (`src/urbansim/economy/initialization.py`). Optional M3 foundations are separately configured. The seed and configuration define synthetic initial conditions; no M4 input creates the population.

`MinimalEconomySimulation` composes that initial state, `Ledger`, `StateCell`, `EconomicEventTransaction` and `Scheduler`, then registers stage handlers and invariants (`src/urbansim/economy/simulation.py`). The desktop worker initializes off the GUI thread and reports named phases (`src/urbansim_app/simulation_worker.py`).

## Fixed monthly stage order

`MONTHLY_PIPELINE` in `src/urbansim/simulation/scheduler.py` is authoritative:

1. `INFORMATION_UPDATE`: prior observations, optional bounded adaptation and configured price/shock information.
2. `DECISIONS`: individual preferred quantities and labor applications.
3. `SUBMISSION`: submission boundary.
4. `VALIDATION`: application eligibility/offer checks.
5. `INTERACTIONS`: labor matching, affordable payroll reservation and firm production.
6. `SCHEDULED_EVENTS`: due queued events ordered by scheduler keys.
7. `SETTLEMENT`: wages, household contributions, effective demand, external trade, sales, banking, government debt service and configured spending, as applicable.
8. `STATE_UPDATE`: post-interaction updates such as optional price observations/changes.
9. `INVARIANTS`: registered checks on economic state, Ledger and physical stock.
10. `MONTHLY_CLOSE`: immutable close snapshot, metadata and clock advance.

The engine registers handlers for information, decisions, submission, validation, interactions, settlement and state update (`src/urbansim/economy/simulation.py`). The scheduler itself handles queued events, invariant hooks and close. It orders actions but delegates their content to economic mechanisms. A stage snapshots state and RNG before handling; a raised stage exception restores scheduler state, RNG, queue/history and snapshot counters (`src/urbansim/simulation/scheduler.py`). This is an in-memory stage boundary, not a persisted checkpoint. Separately, each monetary event uses `EconomicEventTransaction` for the state/Ledger boundary (`src/urbansim/simulation/event_transaction.py`).

## Month close and replay

`MinimalEconomySimulation._run_month` captures opening cash/inventory, asks the scheduler to run one month, then builds `MonthlyMetrics` from final state and the Ledger, including reconciliation flags and failure counts. It appends the close and metrics only after construction (`src/urbansim/economy/simulation.py`). `run()` repeats until the configured horizon; a further `run_month()` is rejected. Reproducibility metadata includes seed, named RNG states, configuration fingerprint and software/config versions. Stable UUIDs, ordered event processing and controlled RNG streams support same-input replay; see `tests/test_scheduler.py`, `tests/test_economy.py` and `tests/test_m61_experimental_runner.py`. These tests were not rerun here.

The desktop `SimulationWorker` calls the same `run_month`, passes cooperative checkpoints, and publishes `MonthlySnapshot.from_metrics` only after a close (`src/urbansim_app/simulation_worker.py`). Pause, step, cancellation and shutdown change control flow at safe boundaries; they do not redefine scheduler stage order. A completed month is the unit exposed by dashboard history (`src/urbansim_app/main_window.py`, `dashboard_views.py`). Do not infer that a displayed Month 0 means no engine work has occurred.

## Caveats for final explanation

Process-local event atomicity and scheduler rollback are distinct; neither is a crash-safe database transaction. Failure/retry status may be recorded without a successful monetary posting. A full 12/24-month run at the 10,000-person target was not verified by v1.1 closeout (`docs/V1.1_CLOSEOUT.md`).


## Inspection, replay and continuation

Only published monthly closes enter the timeline. Selecting a close does not advance the scheduler or post a journal. Cancellation retains published history and drops the running engine. A seeded rerun rebuilds the simulation from matching settings and ordered inputs. An M6 checkpoint reuses a completed experiment pair. Neither frozen close records nor M6 checkpoints restore a live engine or create a branch. [Temporal verification](../../v1.2/V1_2_1_CHANGE_RECORD.md)
