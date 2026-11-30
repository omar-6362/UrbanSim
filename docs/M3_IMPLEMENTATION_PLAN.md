# UrbanSim M3 Implementation Plan

This plan follows [M3_SPECIFICATION.md](M3_SPECIFICATION.md) and M1's accounting and scheduler contracts. It is an implementation sequence within M3, not a new milestone breakdown. M3 remains synthetic; no Bengaluru calibration is required.

## Existing foundation

- `src/urbansim/finance/ledger.py` and `money.py`: immutable balanced journals, integer-paise accounting, derived balances, atomic posting. Reuse as the only financial posting authority.
- `src/urbansim/simulation/event_transaction.py`: event-level coordination of a candidate state and optional Ledger transaction. Reuse within its documented single-process, in-memory boundary; do not claim crash or distributed atomicity.
- `src/urbansim/simulation/scheduler.py`: monthly stages, event ordering, named RNG streams, snapshots, invariants, close metadata. Extend only where a specified M3 event or close metric requires it.
- `src/urbansim/economy/model.py`, `simulation.py`, `initialization.py`: current aggregate, config, initial accounts, event execution, and monthly integration. Extend these for M3 state and configuration.
- `market.py`, `production.py`, `labour.py`, `metrics.py`: existing domestic demand, sales, inventory, labor, production and reporting behavior. Extend market, inventory, and metrics rather than replacing M2 rules.
- `proposals.py`, `coordination.py`, `state_effects.py`: existing intent/validation/state-operation infrastructure. It does not post journals; route every financial effect through the Ledger and event boundary.

Existing tests in `test_ledger.py`, `test_money.py`, `test_event_transaction.py`, `test_scheduler.py`, and `test_economy.py` protect the foundation. `test_proposals.py` and `test_coordination.py` cover proposal infrastructure. Keep these regressions intact.

## Dependency-ordered implementation sequence

### 1. Shared entities, accounts, and accounting contracts

**Objective:** Add the minimum bank, deposit, government, debt-holder, external-sector, price, and shock records/configuration needed by later increments. Define account ownership, stable IDs, opening positions, provenance, and event-to-journal links.

**Files:** Extend `economy/model.py`, `initialization.py`, `metrics.py`, `simulation.py`, and `economy/__init__.py`; reuse the finance and event-transaction modules. Add focused economy tests.

**Behavior/invariants:** Initial positions are configurable, not invented. Every opening financial position has a counterpart and balanced opening journal entries. Deposit and debt-holder claims have stable identities. Financial amounts remain integer paise; physical quantities remain separate.

**Completion:** Opening bank, government, deposit, reserve, equity, debt and external-sector records reconcile without changing M2 outcomes when M3 flows are disabled or zero-configured.

### 2. Banking, deposits, and firm loans

**Objective:** Implement one commercial bank; deposits for permitted domestic holders; firm-only loans; loan-created deposits; fixed configurable rates/maturities; scheduled principal, interest accrual/payment, arrears, default and recovery events.

**Files:** Extend model, initialization, simulation and metrics; add a small `economy/banking.py` only if keeping the existing simulation module readable requires it. Use Ledger and `EconomicEventTransaction.execute_event()` for each financial/state event.

**Invariants/tests:** Bank balance sheet; bank deposit liabilities equal depositors' assets by account/relationship; loan assets equal borrower liabilities; loan creation does not double-count the created deposit; principal roll-forward; accrued/paid interest and arrears reconciliation; affordability/credit-limit checks; atomic posting and retry failure injection. Liquidity and solvency are reported separately using configured definitions.

**Completion:** A firm loan lifecycle can run deterministically end-to-end, with no household credit, interbank settlement, credit scoring, or collateral model.

### 3. Government taxation, expenditure, transfers, and debt

**Objective:** Add one consolidated government, annual budget configuration/monthly actuals, personal wage-tax assessment and collection, purchases, household transfers, borrowing, debt principal, and interest. Corporate profit tax is deferred by M3 specification.

**Files:** Extend model, initialization, simulation, and metrics; add `economy/government.py` only if needed to keep fiscal calculations separate and straightforward.

**Invariants/tests:** Tax assessment is distinct from collection; wage tax reconciles to Ledger entries; budget actuals and fiscal balance reconcile; transfers match government expenditure and recipient income without counting as output; holder debt assets equal government debt liabilities; opening debt plus borrowing less principal repaid equals closing debt; interest is separate. Test failed posting and retry.

**Completion:** Monthly fiscal records and annual budget actuals reconcile. No multiple government levels, political decision-making, or corporate tax receipts are introduced.

### 4. Dynamic domestic prices

**Objective:** Replace M2's fixed-price assumption with monthly bounded domestic price adjustment while preserving inventory and unmet demand.

**Files:** Extend `model.py`, `market.py`, `simulation.py`, config/provenance, and `metrics.py`; add price logic to `market.py` unless it makes that module materially unclear.

**Timing:** Calculate current-month prices from completed previous-month market observations. Do not use current-month trade in that price calculation.

**Invariants/tests:** Configured floor/ceiling, movement direction under excess demand/supply, deterministic calculation, nominal price history, real price relative to configured base period, and continued inventory/unmet-demand accounting. Coefficients, epsilon/floor, and bounds are configuration, not silently chosen policy.

**Completion:** Dynamic prices preserve disequilibrium; they do not instantly clear markets.

### 5. External trade and exchange-rate representation

**Objective:** Add one aggregate external counterparty; imports respond to domestic demand and external availability, exports to external demand and domestic production availability; preserve INR integer-paise journals and separate physical quantities.

**Files:** Extend `model.py`, `market.py`, `simulation.py`, `metrics.py`, and configuration. Add `economy/trade.py` only if trade planning/records cannot stay clear within `market.py`.

**Timing:** After current prices are set, process imports and exports using configured external prices and the current domestic price; then reconcile domestic availability, inventory, and trade. Trade feeds observations for the next month's price.

**Invariants/tests:** Imports are not domestic output; imported quantity enters physical availability exactly once; exports do not exceed available domestic supply; trade quantities and monetary values reconcile; FX conversion, provenance, and rounding follow M1. Test determinism and failure/retry through the event boundary.

**Completion:** Trade interacts with the domestic market without foreign agents, detailed capital flows, or full multi-currency accounting.

### 6. Economic shocks

**Objective:** Implement only demand, supply, and financial availability shocks. Demand shocks temporarily increase or decrease configured demand; supply shocks temporarily reduce configured production or available supply; financial availability shocks temporarily reduce configured spendable availability without changing Ledger balances or creating transactions. Each records target, magnitude, start, duration, bounds, and applied effect. Productivity shocks and input/import-price shocks are deferred and are not required for M3 completion. This deliberately lightweight scope avoids expanding economic and accounting complexity.

**Files:** Extend model/config, simulation/event records, scheduler only if existing scheduled-event support is insufficient, RNG setup, and metrics. Add `economy/shocks.py` only if it keeps explicit shock scheduling/application simpler than embedding it in simulation.

**Invariants/tests:** Explicit effects only; no hidden cascades. Seeded reproducibility where randomness is configured; targets and durations are honored; bounds hold; exogenous shock records remain distinguishable from endogenous shortages/defaults; event failures do not partially commit.

**Completion:** Configured shocks are auditable, reproducible, and affect only their specified mechanisms.

### 7. Cross-domain integration and monthly close

**Objective:** Integrate bank, government, prices, trade, and shocks in the M1 monthly pipeline and produce reconciled close metrics.

**Files:** Primarily `economy/simulation.py`, `metrics.py`, and focused integration tests; adjust scheduler only if a documented M1 stage contract requires it.

**Invariants/tests:** Ledger balance and event/state consistency; bank and government balance-sheet identities; deposits/loans/debt claims reconcile; tax, fiscal, interest, and trade flows reconcile; imports/domestic production/exports/inventory reconcile physically; monthly price chronology is respected; shock records and RNG metadata reproduce; full-run twin configurations match across state, journals, event history, closes, and metrics.

**Completion:** The integrated synthetic economy completes the configured horizon with every monthly close passing its accounting, physical, temporal, and reproducibility checks.

## Decisions and configuration

The specification already settles the structural baseline: one commercial bank, one consolidated government, one aggregate external sector, firm-only lending, wage income tax, deferred corporate profit tax, monthly bounded prices, three explicit shock categories (demand, supply, and financial availability), deferred productivity and input/import-price shocks, and the price/trade order above. These are not approval questions.

Rates, maturities, credit limits and affordability formula, reserve/liquidity safeguards, wage-tax rate and timing, budget allocations, purchases/transfers, borrowing and interest terms, external prices/supply/demand, exchange rate and quotation, price adjustment coefficient/bounds/base period, shock distributions/targets/bounds/timing, and opening amounts can remain explicit configuration. Do not invent defaults as policy.

Resolve only structural blockers before the affected increment: (1) account/claim representation for the bank reserve asset and its opening counterpart without central-bank or interbank settlement; (2) how deposit accounts relate to M2's existing cash accounts, including any opening transfer/conversion; (3) a basic, explicitly configured liquidity safeguard and the events/responses it governs; (4) a borrowing/repayment source for government debt that preserves balanced counterpart journals. Keep these as simple representations; if implementation can model them as ordinary configured accounts and events consistently with M1, no further architecture approval is needed.

## Scope controls and principal risks

- Keep the M3 entities in the existing economy aggregate and use the existing Ledger/event boundary. Do not create a generic banking framework, bond market, multi-bank settlement system, or distributed transaction layer.
- Do not add household loans, profit tax, inventory valuation/COGS for tax purposes, real data, Bengaluru geography, or sophisticated monetary/financial policy.
- Do not let balanced journals stand in for stock-flow checks. Validate physical imports, exports, production, inventory, and sales independently.
- Preserve M2 defaults/behavior where M3 features are absent or zero-configured; add regression tests for that boundary.
- Keep all M3 coefficients and magnitudes traceable in configuration and monthly reproducibility metadata. No empirical calibration or numerical acceptance threshold is implied.
- Main integration risks are double-counting deposits or transfers, conflating principal and interest, inconsistent opening balances, treating imports as output, allowing exports beyond supply, and same-month price/trade feedback. The sequence and invariants above address these directly.
