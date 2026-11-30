# UrbanSim M3 — Complete Semi-Open Economy

**Status:** M3 baseline specification. Economic parameters remain configurable; this is a synthetic model and is not calibrated to Bengaluru data.

## 1. Purpose and scope

M3 extends the M2 minimal economy into a coherent semi-open system in five areas:

1. Banks and financial institutions.
2. Government.
3. External trade.
4. Domestic price mechanisms.
5. Economic shocks.

M3 reuses M2's individuals, households, firms, labor market, production, goods market, inventory, Ledger, scheduler, event transaction boundary, and reproducibility facilities. This document does not add milestone numbers or change M1/M2. Real-world datasets, Bengaluru geography, and empirical calibration are not required.

## 2. Governing invariants

- Posted monetary transactions are immutable, balanced double-entry journals in integer paise. Balances are derived from posted Ledger entries.
- The Ledger remains the authority for financial posting. A balanced journal alone does not establish physical feasibility.
- Financial stocks and flows remain distinct from physical quantities and production.
- Event-level state and Ledger changes use `EconomicEventTransaction` and its documented in-memory guarantee. M3 does not claim crash-safe, distributed, or cross-process atomicity.
- The scheduler retains M1 event ordering, monthly stages, deterministic execution, and close checks. Stochastic behavior uses recorded seeds and named RNG streams.
- Depositor assets and bank deposit liabilities; bank loan assets and borrower liabilities; principal, accrued interest, paid interest and arrears; liquidity and solvency; tax liability and collection; government purchases and transfers; debt principal and interest; imports, exports, domestic production and inventory; and nominal and real prices are separate concepts and records.

## 3. Banks and financial institutions

### 3.1 Baseline

Begin with one representative commercial bank. Individuals, households, firms, and government may hold deposits. M3 lending is limited to firms; household consumer credit is deferred. Loan origination creates a bank loan asset and a corresponding deposit liability, rather than representing a transfer of an existing depositor's funds.

Use configurable credit limits and basic affordability checks, fixed configurable interest rates and maturities, and scheduled principal repayments. Accrued interest, paid interest, and principal are recorded separately. Missed payments become arrears; default and recovery are explicit events. Reserves are represented as a bank asset, but interbank reserve settlement is outside scope. Liquidity and solvency remain distinct.

### 3.2 Accounting and checks

The bank balance-sheet identity is:

\[
Assets = Liabilities + Equity
\]

For a simplified loan origination, the bank's books debit its loan asset and credit its deposit liability. The borrower's books debit its deposit asset and credit its loan liability. These are the two sides of the same loan-created deposit, not two deposits or two additions to aggregate money. Reconcile the bank's deposit liability to depositors' assets and the bank's loan asset to borrowers' liabilities by shared account/contract identity; do not sum counterpart entries as separate money stocks. Loan balances reconcile as opening principal plus new principal less principal repaid; interest accrual, payment, and arrears reconcile separately. Reserve, liquidity, and solvency measures must not be conflated.

No sophisticated credit scoring, collateral valuation, provisioning, or dynamic monetary policy is included.

## 4. Government

Use one consolidated domestic government. M3 revenue includes personal income tax on wages; tax liability and actual collection are distinct. Corporate profit taxation is deferred because M2's simplified revenue-minus-wages measure is not a sufficient taxable-profit measure. Do not include or assume corporate profit-tax receipts in M3 revenue, fiscal balance, or tax reconciliation. Corporate profit taxation may be introduced in a later extension once the accounting model supports a coherent calculation of revenue, operating expenses, inventory costs, cost of goods sold (COGS), interest expenses, and applicable deductions. Preserve the distinction between reported operating performance and taxable profit. Do not add inventory valuation or COGS accounting solely to enable corporate taxation in M3. Expenditure distinguishes government purchases from household transfers. A transfer is government expenditure and recipient income; it is not new aggregate output.

Represent government borrowing and debt explicitly. Initially, domestic agents and the representative bank may hold government debt; record each holder's debt asset against the government's matching debt liability. Reconcile the aggregate holder assets to government debt without adding a bond market or debt trading. Track fiscal balance, opening debt, borrowing, principal repayment, and closing debt; record interest separately from principal. Use a configurable annual budget and track monthly actuals. Avoid multiple government levels and complex political decision-making.

Required reconciliations include personal wage-tax assessed versus collected, government receipts and payments against Ledger entries, transfers matched to recipient income, and debt roll-forward. Corporate profit-tax receipts are outside M3 scope. Purchases and transfers must not be double-counted as production.

## 5. External trade

Use one aggregate external sector representing the rest of the world; do not create foreign countries or foreign firms. Imports respond to domestic demand and external supply availability. Exports respond to external demand and domestic production availability. External prices and exchange rates are configurable.

Accounting is INR-based and uses integer paise. Record trade quantities separately from monetary values. Preserve exchange-rate provenance and conversion and rounding information where applicable, following M1's currency precision, source/time, rate, rounding-method, and rounding-difference requirements. Detailed cross-border capital flows and full multi-currency accounting are deferred.

Imported supply is distinct from domestic production. Import quantities must enter the relevant physical availability/inventory flow and must not be counted as domestic output. Export quantities must leave domestic availability and reconcile with export records and monetary receipts. External-sector counterpart records must allow domestic journals to balance without inventing individual foreign agents.

For each month, use completed previous-month market observations to calculate the current month's domestic price. Then process current-month imports and exports using applicable configured external prices and the current domestic price. Finally reconcile domestic availability, inventory, and trade quantities. Current-month trade therefore cannot feed back into the price already calculated for that month; its market effects inform the next month's price calculation.

## 6. Domestic prices

Prices adjust monthly. Excess demand pushes prices upward; excess supply pushes prices downward. Adjustment speed and minimum/maximum bounds are explicit configuration. Prices do not instantly clear markets; inventory and unmet demand remain meaningful. Record nominal prices and support real prices relative to a configured base period. Defer aggregate price indices until multiple goods exist.

M1 §15 provides a bounded excess-demand adjustment equation as a candidate, not an approved universal rule. If used, its coefficient, bounds, supply floor/epsilon, timing, and any rounding behavior must be explicit configuration. No coefficient or policy value is implied by this specification.

Price tests must establish configured bounds, deterministic adjustment from identical inputs, and the direction of movement under excess demand and excess supply. Price changes are state changes, not rewrites of historical transactions.

## 7. Economic shocks

M3 implements three explicit shock categories:

1. **Demand shocks** temporarily increase or decrease configured demand.
2. **Supply shocks** temporarily reduce configured production or available supply.
3. **Financial availability shocks** temporarily reduce configured financial availability, such as individual spendable cash used when forming affordable demand. They do not alter Ledger balances or create financial transactions.

Each shock records an explicit target, magnitude, start date, and duration. Effects are bounded by configuration. Use seeded randomness only where the configured shock mechanism requires it, and record each shock as an event. Shocks affect the economy through these explicit model mechanisms; do not add hidden automatic cascades. Distinguish exogenous shocks from endogenous disruptions such as inventory shortages or loan defaults. Simultaneous configured shocks are applied in a deterministic order, and each effect is limited to its configured target and active duration.

Productivity shocks and input/import-price shocks are deferred and are not required for M3 completion. Keeping the M3 shock subsystem limited to demand, supply, and financial availability shocks avoids expanding its economic and accounting complexity. The specific targets, units, magnitude distributions, start/duration distributions, overlap rules, and propagation channels remain configuration details where not otherwise established by the implemented contracts. No shock category implies an automatic response by an agent or institution.

## 8. Entities and relationships

M3 extends the existing M2 economy with the minimum records needed for the above contracts:

- A representative bank, its accounts, reserve asset, and financial balance-sheet records.
- Deposit relationships linking eligible domestic holders to bank deposit liabilities.
- Firm loan contracts linking borrower, bank, loan asset/liability accounts, terms, payment schedule, and principal/interest/arrears history.
- One consolidated government with accounts, budget configuration, tax assessments/collections, purchases, transfers, borrowing, debt, principal repayment, and interest records.
- One aggregate external-sector counterparty and trade records for product, physical quantity, external price, exchange rate where applicable, INR value, and rounding provenance.
- Monthly domestic nominal prices and configured base-period references for real-price calculations.
- Explicit shock event records with target, magnitude, start, duration, and applied effect.

Entity and event identifiers use existing UUID conventions. State-changing events remain auditable and tied to their month/timestamp and, when monetary, to posted Ledger transactions.

## 9. Monthly integration and dependencies

Preserve the M1 staged pipeline: begin month; information/expectations; agent decisions; submission; validation; market and institutional interactions; scheduled events; settlement and posting; stock/state updates; invariants; monthly close; advance.

The following is the implementation order within M3, not a new milestone breakdown:

1. Shared entities, accounts, and accounting contracts.
2. Banking, deposits, and loans.
3. Government taxation, expenditure, transfers, and debt.
4. Dynamic domestic prices.
5. External trade and exchange-rate representation.
6. Economic shocks.
7. Cross-domain integration, reconciliation, and monthly close.

Banking depends on Ledger account and event contracts. Government uses those same contracts for tax, spending, transfers, and debt. Dynamic prices extend the existing domestic goods market. External trade depends on domestic market quantities and configured prices; imported costs and external prices can feed back into domestic supply and prices. Shocks depend on explicit target mechanisms in the relevant components. Monthly close reconciles all domains after their events have run.

The monthly price/trade order is specified in §5: previous-month completed observations determine current prices; current-month trade uses those prices; trade and inventory reconcile after trade and feed the next price calculation.

## 10. Verification expectations

Tests and monthly invariants cover:

- Balanced journals, integer-paise amounts, atomic event posting, and no partial Ledger/state event commits within the documented `EconomicEventTransaction` boundary.
- Deposit assets and bank liabilities; loan assets and borrower liabilities; bank balance-sheet identity; repayment, interest, and arrears roll-forward.
- Separate liquidity and solvency checks using configured definitions.
- Tax liability versus collection; government purchase versus transfer; fiscal balance and debt roll-forward; matched transfer records without output double-counting.
- Trade quantities and monetary values; imports versus domestic production; exports versus available domestic stock; exchange conversion provenance and rounding.
- Monthly price bounds, adjustment direction, deterministic results, nominal price records, and real-price base-period calculations.
- Seeded shock reproducibility, event target/date/duration, configured bounds, recorded effects, and explicit rather than hidden propagation.
- Cross-domain accounting, physical stock-flow reconciliation, monthly close, and repeated runs with identical complete configurations and seeds.

No numerical acceptance thresholds are established here. Thresholds and policy parameters remain explicit configuration or require a later decision. Verification of implementation correctness is distinct from empirical validation; M3 results remain synthetic.

## 11. Out of scope

- Multiple competing banks and interbank markets.
- Central-bank operations and monetary-policy agents.
- Household consumer lending.
- Sophisticated credit scoring, collateral valuation, and bank-risk modeling.
- Multiple government levels and intergovernmental fiscal systems.
- Detailed foreign countries and foreign agents.
- Full multi-currency accounting and complex international capital flows.
- Multiple sophisticated price-formation models.
- Large catalogues of interacting shocks.
- Empirical calibration to Bengaluru.
- M4/M5 capabilities not included in the five M3 areas.

## 12. Configuration and unresolved implementation details

The following values and formulas must be supplied as configuration or settled explicitly before the affected behavior is implemented:

- Interest rates, maturities, credit limits, affordability definition, repayment timing, and treatment of arrears/default/recovery.
- Reserve and liquidity safeguards and their measurement periods.
- Personal wage-tax rate and assessment/collection timing, annual budget allocation, government purchase mix, transfer amounts/eligibility, borrowing rules, and debt interest terms.
- External prices, supply availability, external demand, exchange-rate value/quotation/source/time, and currency minor-unit handling.
- The domestic price-adjustment coefficient, supply floor/epsilon, bounds, observation timing, and base period for real prices.
- Shock target catalogue, units, configured bounds, distributions, durations, overlap behavior, and propagation rules.
- Initial bank/government/external-sector balances and their opening journal counterpart entries. Configure all initial amounts without assuming numerical values. Bank reserves, deposits, equity, government debt and debt holders, and other opening financial positions must have corresponding accounts/claims and be initialized through balanced opening journal entries; opening assets, liabilities, and equity must reconcile.

These are configurable assumptions, not empirical facts or policy values. Do not silently choose values and describe them as established economic policy.
