# Technical architecture reference

## Implemented package boundaries

The current core is Python 3.13 (`pyproject.toml`, version 0.1.0), organized under `src/urbansim`:

- `economy/model.py`: typed configuration and records for individuals, households, memberships/contributions, firms, products, inventory, labor, bank/deposit/loan, government, external trade and shocks. Monetary values are paise; physical quantities are integer product units.
- `economy/initialization.py`: deterministic synthetic entity/account creation, stable UUID5 identities and balanced opening journals; optional M3 financial foundation.
- `economy/labour.py`, `production.py`, `market.py`: decisions/matching, constrained production, affordable demand, proportional allocation and sale state updates.
- `economy/banking.py`, `government.py`, `trade.py`: domain operations/plans. Financial postings remain Ledger transactions; foreign settlement is recorded outside the domestic Ledger.
- `economy/simulation.py`: registers domain behavior on scheduler stages, constructs transactions, coordinates state and Ledger events, retries pre-commit failures and checks invariants.
- `economy/metrics.py`: period metrics derived from state and posted Ledger transactions.
- `finance/money.py`, `finance/ledger.py`: integer money helpers, immutable journal records, validation, atomic posting, reversal and derived balances.
- `simulation/scheduler.py`: monthly clock/stages, event queue/status/history, named RNG streams, snapshots, invariants and close metadata.
- `simulation/event_transaction.py`: in-memory candidate-state plus optional Ledger-post boundary.
- `simulation/proposals.py`, `coordination.py`, `state_effects.py`: immutable intent/validation/state-operation infrastructure; it is not the active minimal-economy transaction posting route.

The native PySide6 window owns display controls. The simulation worker owns the live engine and retains immutable published closes. A separate experiment worker runs matched M5/M6 comparisons and validates completed-pair checkpoints. The GIS worker loads the fixed M4 sources and provides local MapLibre/WebChannel queries. M5 changes authorised preference parameters through a bounded deterministic rule. Trained ML remains deferred.

The timeline and dashboard month selector address the same published records. The worker uses retained closes for historical queries and captures a compact bank-position summary at publication. Historical finance prevents fallback to live balances or operations. Executable branching would require additional Ledger and scheduler continuation state. [Temporal architecture diagram](Diagrams_and_Visuals/Diagrams/temporal_navigation.mmd)

## Architecture flow

`MinimalEconomySimulation` initializes an `EconomyState`, `Ledger`, and `StateCell`, registers stage handlers, then advances monthly stages. A handler computes a candidate; for monetary events it supplies a pending `JournalTransaction`; the event manager validates identity/version and domain constraints, posts via the Ledger, then replaces state. The scheduler records ordering/lifecycle and produces a frozen close snapshot. Metrics inspect committed period facts and Ledger entries.

The atomicity promise is narrow: a single-process, in-memory event couples one candidate-state replacement with one Ledger post. It is not crash-safe, durable, distributed, or a guarantee across a whole month. External side effects must not be performed inside preparation/validation callbacks.

## Monthly stage view

1. begin/clock; 2. information update; 3. decisions; 4. submission/validation; 5. market/institution interactions; 6. scheduled events; 7. settlement/posting; 8. stock/state update; 9. invariants; 10. monthly close; 11. advance. Exact stage names/order are in `SimulationStage` and the registered handlers in `economy/simulation.py`; M1 §25/§19 contracts govern interpretation. Scheduled events order by timestamp, priority, event ID. An event exactly on the first instant of a month executes in that monthly period.

## Diagram sources

See `Diagrams_and_Visuals/Diagrams/architecture.mmd`, `entities.mmd`, `money_flows.mmd`, `ledger.mmd`, `banking.mmd`, `government.mmd`, `trade_and_settlement.mmd`, and `lifecycle.mmd`. These diagrams describe current package-level behavior and explicitly label external settlement and future layers.

## Source references

- [M1 specification](../docs/M1_SPECIFICATION.md), especially §9–§20, §25 and §27.
- [M2 minimal economy](../docs/M2_MINIMAL_ECONOMY.md) and [event atomicity](../docs/M2_EVENT_ATOMICITY.md).
- [M3 specification](../docs/M3_SPECIFICATION.md), [M3 implementation plan](../docs/M3_IMPLEMENTATION_PLAN.md).
- `src/urbansim/economy/simulation.py`, `model.py`, `initialization.py`, `metrics.py`.
- `src/urbansim/finance/ledger.py`, `money.py`.
- `src/urbansim/simulation/scheduler.py`, `event_transaction.py`.
