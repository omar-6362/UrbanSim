# M2 minimal economy and twelve-month run

This is a small synthetic implementation of M1 §27.3–27.5. Its parameters
are reproducible modelling assumptions, not measured facts about Bengaluru.
The Ledger remains the authority for financial balances; the simulation state
stores relationships, physical quantities, and audit facts.

## Entities and synthetic configuration

`EconomyConfig` defaults to 100 individuals, 10 firms, 12 months, a single
citywide market, five positions per firm, and deterministic start-of-month
periods. `CONFIG_VERSION` and a canonical configuration fingerprint are
attached to monthly close metadata. Entity IDs use UUID5 names derived from
the run seed and stable entity keys. Individual skills cycle through the
configured categories; productivity, reservation wages, and preferred
consumption quantities are drawn from the `initial_population` RNG stream.
Labour application choices and matching ties use the separately named
`labour_matching` stream. Every generated domain entity records
`SyntheticProvenance`.

Initial individual and firm cash is introduced by one balanced opening
transaction, with an opening-equity counterpart for each owner. Household
cash accounts and inventory start at zero. No unexplained opening inventory
or cash is created.

## Economic baseline choices

These are intentionally configurable M2 assumptions where M1 specifies a
mechanism but does not prescribe empirical values:

- Each individual is in one initial household membership record. Membership
  is time-bounded and can be queried historically. It does not confer account
  access or pool member funds.
- The default household contribution is zero. A configured nonzero contribution
  is a separate individual-to-household Ledger transaction, recorded for the
  contributing member. The household has its own account. There is no automatic
  equal share or household income attribution.
- Expense-share arrangements require explicit member basis-point shares that
  sum to 10,000. The default run has no shared household expenses; there is no
  unspecified decision-maker that would authorise a purchase on behalf of a
  household.
- Each firm produces one citywide product. The fixed-proportions recipe has
  one physical input: effective employed labour hours. Effective hours are
  contracted hours multiplied by the worker's productivity in permille; output
  is the lesser of recipe-feasible units and configured firm capacity. The
  recipe coefficient is hours per output unit. There are no material inputs,
  spoilage, or inventory losses in this baseline.
- The synthetic labour baseline uses fixed vacancy wage offers and reservation
  wages. Skill and hours are hard eligibility constraints; individuals choose
  and accept an offer using their reservation wage. Firms rank accepted
  applications using configured skill preference and worker productivity;
  seeded UUID-stable tie-breaking resolves equal scores. Employment is created
  only for an accepted, validated vacancy match.
- Every modeled individual is counted in the labour force. The prototype has
  no participation or inactivity state, so its unemployed count should not be
  interpreted as a calibrated labour-force unemployment rate.
- Individuals choose configured preferred unit demand. Effective demand is
  capped by the individual's own available cash after that month's wage
  settlement. No credit is available. A single fixed-price product market
  allocates shortages proportionally using integer largest remainders and UUID
  tie-breaking. Only paid quantities count as consumption and sales.
- All wage costs are expensed when paid. Firm profit is Ledger-derived sales
  income less wage expense. Finished-goods inventory is tracked physically,
  without a monetary carrying value in this minimal increment; no inventory
  capitalization or cost-of-goods-sold policy is asserted.

## Monthly pipeline and event boundary

The simulation registers stage handlers on the existing scheduler and follows
its M1 order:

1. Information update.
2. Individual decisions, including labour applications and consumption
   preferences, from the same stage-start state.
3. Submission and validation.
4. Labour matching and employment-state changes, followed by production.
5. Scheduled events, including a deterministic event timestamped exactly at
   the first instant of each month.
6. Wage and configured household-contribution settlement, effective demand,
   proportional allocation, and paid sales.
7. State update, invariants, and monthly close.

Every economic state change uses the existing `EconomicEventTransaction`
`execute_event()` API. Financial transactions go only through `Ledger`; each
wage, contribution, and buyer/seller sale has one balanced journal transaction
coordinated with its physical state/event record. Stable event IDs and payload
fingerprints make committed retries idempotent. A failed pre-commit event is
retained for same-identity retry. Monthly close is blocked while a retryable
event remains unresolved. Earlier successful events remain committed; the
month is not rolled back as one transaction.

The simulation uses one StateCell and one event transaction manager, in one
process, consistent with the current event-transaction concurrency boundary.
There is no durable idempotency or process-crash recovery.

## Metrics and checks

Monthly metrics are derived from current domain state and posted Ledger
transactions. They include population, employment, open vacancies, active
household membership, explicit household contributions/shared expenses,
individual wage income/consumption/cash savings, firm output/sales/inventory/
revenue/wage cost/profit, effective demand/fulfilled/unmet demand, failed and
rejected event attempts, and reproducibility metadata.

At monthly close the model checks Ledger invariants, individual/employment and
vacancy consistency, wage settlement, nonnegative inventory, the physical
inventory identity, production capacity and labour input, effective-demand
bounds, posted transactions for committed economic records, and household
cash against explicit contribution records. It reports inconsistency rather
than repairing it.

## Deferred functionality and limitations

This is not a calibrated economic forecast. It has no employment termination,
multiple jobs, firm ownership governance or dividends, household expense
execution, material-input supply chains, inventory monetary valuation,
taxation, credit, imports/exports, price adjustment, spatial access, or
geography. A failed event can be retried only while the process and in-memory
outcome records remain available. Python cannot prevent a user-supplied
preparation or validation callback from performing external I/O; the event
transaction contract requires these callbacks to remain pure.
