# Glossary and references

## Glossary

| Term | Meaning in this project |
|---|---|
| Agent | Explicit computational economic actor with state and decision rules; current implementation uses individual, household-associated, firm, bank, government and aggregate external-sector records. |
| Aggregate external sector | One modeled representation of the rest of the world; no foreign-agent population. |
| Atomic event | In-memory operation coupling a candidate economy-state replacement with an optional Ledger post inside one process. Not crash-safe or distributed. |
| Affordable demand | Preferred units the individual can fund at the current price from available cash, after applicable demand/financial shock adjustments. |
| Arrears | Contractual payment amounts unpaid by due date, recorded separately from paid interest/principal. |
| Balance sheet identity | Assets reconcile to liabilities plus equity under defined account scope. |
| Basis point | One hundredth of one percent; 10,000 basis points = 100%. |
| Cash account | Domestic INR monetary balance used for direct settlement in the active model. Distinct from bank deposit claim. |
| COGS | Cost of goods sold; no comprehensive inventory valuation/COGS model is used to enable corporate taxation in M3. |
| Deposit | Holder asset and representative bank liability; not a cash account or an additional amount of money. |
| Double-entry | Every posted journal has equal total debits and credits, in integer paise. |
| Economic shock | Configured, exogenous, bounded, time-limited change applied to an explicit model mechanism. Current scope: demand, supply, financial availability. |
| Event queue | Deterministically ordered scheduled events; order uses timestamp, priority and event ID. |
| External settlement position | Foreign-side amount recorded in external-sector records; outside domestic Ledger under the approved accounting choice. |
| FX | Foreign exchange; conversion of foreign trade value into domestic equivalent with configured exchange-rate provenance and rounding records. |
| Inventory reconciliation | Physical opening stock + production + imports − exports − sales = closing stock. |
| Ledger | Journal system that validates and stores posted transactions; account balances derive from posted journals. |
| Liquidity | Ability to meet near-term payments from available liquid assets/reserves; separate from solvency. |
| Nominal price | Current money price, recorded in paise per modeled unit. |
| Paise | One hundredth of an Indian rupee; smallest posting unit in the Ledger. |
| Real price | Nominal price relative to configured base-period price, expressed by the model's basis-point ratio. |
| Reproducibility metadata | Configuration/version/seed/RNG state information used to audit repeated runs. |
| Solvency | Balance-sheet asset coverage of liabilities under configured accounting definitions; not equivalent to reserve liquidity. |
| Synthetic provenance | Metadata identifying generated records/parameters as synthetic and linking them to a seed/config version. |
| Unmet demand | Affordable demand not fulfilled by available allocated market supply. |

## Primary project references

- `AGENTS.md`: development and ML governance instructions.
- `README.md`: project vision and broad platform direction; some wording describes future capabilities.
- `docs/PROJECT_OVERVIEW.md`: conceptual architecture/agent vision; planned capabilities must not be mistaken for implementation.
- `docs/M1_SPECIFICATION.md`: authoritative model contracts and future candidates; especially §§9–20, 25–27, 30–31.
- `docs/M2_MINIMAL_ECONOMY.md`: implemented synthetic M2 assumptions, stage order, metrics and limitations.
- `docs/M2_EVENT_ATOMICITY.md`: event boundary and explicit limits.
- `docs/M3_SPECIFICATION.md`: M3 scope, invariants, price/trade timing and verification.
- `docs/M3_IMPLEMENTATION_PLAN.md`: M3 dependency sequence and risk controls.

## Source references

- Ledger/money: `src/urbansim/finance/ledger.py`, `money.py`.
- Scheduler/event boundary: `src/urbansim/simulation/scheduler.py`, `event_transaction.py`.
- Economy state/config and initialization: `src/urbansim/economy/model.py`, `initialization.py`.
- Domain processes: `labour.py`, `production.py`, `market.py`, `banking.py`, `government.py`, `trade.py`.
- Integrated monthly run and invariants: `simulation.py`, `accounting_contracts.py`, `metrics.py`.
- Tests: `tests/test_ledger.py`, `test_event_transaction.py`, `test_scheduler.py`, `test_economy.py`, `test_banking.py`, `test_government.py`, `test_external_trade.py`, `test_shocks.py`, `test_m3_accounting_contracts.py`, `test_m3_integration.py`.

## Geographic data candidates and licensing

M1 §30 lists IISc Bengaluru Urban Information System, OpenCity, OpenStreetMap, Census of India, RBI DBIE and World Bank Data as candidates to investigate. No such source is represented here as downloaded or used. Before use, record dataset version, attribution, license/terms, geographic coverage, date, transformations and reproducible provenance. OpenStreetMap requires attribution and its ODbL terms; check current terms at acquisition. This package embeds no external geographic data or map asset.
