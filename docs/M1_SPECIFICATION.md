# UrbanSim --- M1 Economic Model and System Specification

**Document status:** M1 baseline specification --- conceptually
complete, not yet empirically calibrated or implemented\
**Project:** UrbanSim\
**Initial case study:** Bengaluru, India\
**Primary reporting currency:** Indian rupees (INR)\
**Primary simulation period:** Monthly, with event-driven intraperiod
processing\
**Intended implementation agent:** Codex

------------------------------------------------------------------------

## 1. Purpose and authority

UrbanSim is an adaptive geospatial agent-based economic simulation and
intelligence platform. It is intended to model urban economic,
financial, demographic, institutional, spatial and environmental
dynamics through autonomous agents, stock-flow-consistent accounting,
stochastic processes, geospatial modelling, network analysis and
governed ML-assisted anomaly assessment.

UrbanSim is not merely a city visualisation or a simple agent-based
model. The intended system is modular, mathematically explicit,
reproducible, extensible and empirically calibratable.

This document consolidates the M1 design baseline. It is the reference
for M2 implementation. Where a choice is explicitly labelled
**baseline**, it is an initial implementation mechanism rather than a
claim that the mechanism universally describes real economies. Where a
value is labelled **open calibration**, it must not be invented or
silently hardcoded as an empirical fact.

### 1.1 Model boundary

The initial model is a semi-open urban economy. It models the internal
urban economy while representing the external sector through aggregate
imports, exports, external prices, external demand, exchange rates,
capital flows and exogenous shocks. It does not initially create a
complete population of agents outside the city.

### 1.2 Design principles

1.  Accounting consistency and physical feasibility are hard
    constraints.
2.  Agents retain decision autonomy within explicit constraints.
3.  The scheduler determines when decisions are made and processed, not
    what agents decide.
4.  Monetary and physical quantities are represented separately.
5.  Historical financial records are immutable; corrections use
    reversals and compensating entries.
6.  Stochastic behaviour is reproducible through explicit random seeds
    and recorded configuration.
7.  Market clearing is not assumed to occur instantly or universally.
8.  Calibration uncertainty is explicit; synthetic assumptions are never
    presented as observations.
9.  ML intervention is indirect and parameter-only.
10. The simplest adequate mechanism is preferred over unnecessary
    complexity.

------------------------------------------------------------------------

## 2. M1 completion and implementation boundary

M1 is **conceptually complete at the architectural and baseline
mathematical level**. It is not a claim that every mechanism has been
empirically calibrated, coded, or validated against Bengaluru data.

M1 establishes: - the entity and accounting model; - the software and
data architecture; - the mathematical/economic model structure; - agent
autonomy and ML governance; - simulation timing and execution; -
calibration, validation and experiment requirements; - cross-domain
consistency rules.

M1 does not establish final empirical coefficients, all legal/regulatory
thresholds, or a validated forecast model. Those remain open for later
calibration and validation.

### 2.1 Open calibration values

The following must remain configurable and documented until supported by
suitable evidence: - industry production coefficients and
elasticities; - labour matching efficiency and scoring weights; - price
adjustment speeds and market-specific price bounds; - bank capital,
liquidity and reserve thresholds applicable to the modelled period; -
monetary policy coefficients and target values; - Bengaluru travel-time,
accessibility and residential-location parameters; - environmental
resource capacities and physical loss rates; - ML parameter-intervention
bounds and maximum adjustment sizes; - statistical validation tolerances
and confidence/reporting rules.

### 2.2 Recommended implementation sequence

M2 should begin with the accounting engine and deterministic scheduler.
Then implement individuals and households, firms, labour matching, goods
markets, metrics and reproducible runs.

Initial M2 scale: - approximately 100 individuals; - household objects
linked to individuals; - approximately 10 businesses; - 12 monthly
simulation periods; - synthetic initial data; - household income and
consumption; - firm production and employment; - simple market
interactions; - double-entry transaction recording; - basic metrics and
deterministic seeded runs.

Do not attempt the full long-term architecture in one implementation
step.

------------------------------------------------------------------------

## 3. Global model formulation

Represent the system state as:

\[
X_t=(X^{agents},X^{households},X^{firms},X^{markets},X^{finance},X^{government},X^{geography},X^{environment})
\]

A general transition is:

\[ X\_{t+1}=F(X_t,A_t,E_t,`\varepsilon`{=tex}\_t,`\Theta`{=tex}\_t) \]

where: - (X_t) is the current system state; - (A_t) is the set of agent
decisions submitted for processing; - (E_t) is the set of exogenous
events; - (`\varepsilon`{=tex}\_t) is controlled stochastic variation; -
(`\Theta`{=tex}\_t) is the configured model parameter set.

ML may affect only explicitly authorised components of
(`\Theta`{=tex}\_t), subject to the intervention governance in Section
8. It cannot directly choose or replace (A_t).

The system combines: - discrete monthly accounting periods; -
event-driven intraperiod state changes; - continuous-valued
physical/economic quantities where appropriate; - exact integer monetary
posting units; - stochastic agent behaviour and shocks; - explicit state
transitions and constraints.

------------------------------------------------------------------------

# Part I --- Foundational decision register

## 4. F1 --- Data model (50 decisions)

### 4.1 Identity and conventions

**F1.1** INR is the primary reporting currency; the external sector may
retain foreign-currency prices.\
**F1.2** Monthly periods are the primary simulation clock, with event
timestamps for intraperiod processes.\
**F1.3** Use metric/SI units.\
**F1.4** Every persistent entity has a unique identifier.\
**F1.5** Use explicit data types.\
**F1.6** Separate structured current state from historical records.\
**F1.7** Use UUID identifiers.\
**F1.8** Represent missing data explicitly as null; never silently
substitute zero.\
**F1.9 --- revised:** represent money internally as integer paise, with
canonical rupee/paise presentation. This supersedes the earlier
floating-point-rupees decision.\
**F1.10** Store geographic coordinates in WGS84 latitude/longitude.

### 4.2 Entity relationships

**F1.11** Household membership is represented by historical many-to-many
membership records.\
**F1.12** Businesses may have multiple owners with explicit ownership
shares.\
**F1.13** Employment is a separate relationship connecting individuals
and businesses.\
**F1.14** Financial accounts are separate entities with ownership and
access permissions.

### 4.3 Accounts and transactions

**F1.15** Entities may own multiple accounts.\
**F1.16** Posted transaction records are immutable.\
**F1.17** Every monetary transaction is represented through a
double-entry journal.\
**F1.18** Corrections use reversal and compensating entries; never edit
historical posted transactions.\
**F1.19** Use five account categories: assets, liabilities, equity,
income and expenses.\
**F1.20** Derive account balances from posted journal entries.\
**F1.21** Pending transactions have a separate status and do not affect
posted balances.\
**F1.22** Posting is atomic: all entries succeed or none do.\
**F1.23** Each account uses one currency; create separate accounts for
other currencies.\
**F1.24** Currency conversion records rate, timestamp, source, original
amount and converted amount.\
**F1.25** Negative balances require an authorised overdraft or credit
facility.\
**F1.26** Closed accounts remain historically preserved.

### 4.4 Lending and financial instruments

**F1.27** Loans are separate entities linked to borrower, lender and
accounts.\
**F1.28** Deposits are depositor assets and bank liabilities.\
**F1.29** Credit contracts explicitly define limits, rates, maturity and
repayment schedules.\
**F1.30** Distinguish missed payment, delinquency, restructuring,
default and recovery.\
**F1.31** Collateral is represented separately and linked to loans and
assets, with valuation and ownership.\
**F1.32** Guarantees are explicit relationships with liability limits.\
**F1.33** Accrued interest and paid interest are separate.\
**F1.34** Securities are separate instruments with ownership and
transaction histories.

### 4.5 Institutions and infrastructure

**F1.35** Represent institutions as separate entities classified by
type.\
**F1.36** Track bank reserves and liquid assets separately from total
assets.\
**F1.37** Distinguish credit, liquidity, market and operational risk.\
**F1.38** Distinguish insolvency, resolution, restructuring and
closure.\
**F1.39** Record interbank lending, borrowing and settlement
explicitly.\
**F1.40** Financial institutions maintain reserve accounts with the
central bank.\
**F1.41** Separate payment instructions, clearing and settlement.\
**F1.42** Generate balance sheets, income statements and cash-flow
statements from underlying records.

### 4.6 Traceability and conventions

**F1.43** Preserve historical versions of important entity attributes.\
**F1.44** Audit state changes with actor, timestamp, cause and affected
fields.\
**F1.45** Represent timestamped events explicitly.\
**F1.46** Record seeds, configurations, parameters and software versions
for every simulation run.\
**F1.47** Define explicit references, cardinality and integrity
constraints.\
**F1.48** Use soft deletion/archive and preserve dependent histories.\
**F1.49** Use controlled, documented and extensible
categories/statuses.\
**F1.50** Version schemas and use explicit migrations.

## 5. F2 --- Software and data architecture (94 decisions)

### 5.1 Persistence and data architecture

**F2.1** PostgreSQL + PostGIS is the primary database.\
**F2.2** Use in-memory Python structures for active simulation state.\
**F2.3** Use Parquet for analytical outputs; database records remain
authoritative history.\
**F2.4** Persistent records are the source of truth; runtime state is a
working representation.\
**F2.5** Separate database schemas by domain: agents, economy, finance,
geography, institutions, simulation and analytics.\
**F2.6** Use a relational, normalised model with explicit foreign keys.\
**F2.7** Use SQLAlchemy, retaining SQL for complex queries.\
**F2.8** Use Alembic migrations.\
**F2.9** Use connection pooling.\
**F2.10** Use explicit database transactions with atomic
commit/rollback.\
**F2.11** Add controlled concurrency and consistency safeguards.\
**F2.12** Cache frequently accessed, relatively stable data in memory.\
**F2.13** Take periodic consistent snapshots/checkpoints.\
**F2.14** Automate backups, test restoration and version experiment
outputs.

### 5.2 Data access and quality

**F2.15** Use the repository pattern to separate data access from domain
logic.\
**F2.16** Validate data at ingestion and key state transitions.\
**F2.17** Use Python type hints and Pydantic at external data
boundaries.\
**F2.18** Use batch inserts/updates where appropriate.\
**F2.19** Index primary keys, foreign keys and frequently queried
fields.\
**F2.20** Use PostGIS spatial indexes and operations.\
**F2.21** Partition large history/transaction tables only when
benchmarks justify it.\
**F2.22** Provide documented JSON APIs and Parquet/CSV bulk
interchange.\
**F2.23** Use explicit errors, structured logs and controlled retries
for transient failures.\
**F2.24** Observe query performance, simulation runtime, memory and data
integrity.

### 5.3 Simulation engine

**F2.25** Use a modular simulation engine with independent domain
components.\
**F2.26** Use typed Python classes/dataclasses separate from persistence
models.\
**F2.27** Maintain a central agent registry for identity and lifecycle.\
**F2.28** Use a central discrete-time scheduler with an event queue.\
**F2.29** Define an explicit staged execution pipeline.\
**F2.30** Begin single-process; parallelise only after profiling.\
**F2.31** Use independent seeded random-number generators per
subsystem.\
**F2.32** Make execution deterministic where possible and stochastic
behaviour controlled.\
**F2.33** Use explicit validated state-transition methods.\
**F2.34** Take consistent checkpoint snapshots at defined simulation
boundaries.

### 5.4 Modules and interaction

**F2.35** Separate modules for agents, households, businesses, finance,
government, geography and environment.\
**F2.36** Define explicit interfaces/contracts between modules.\
**F2.37** Use dependency injection, not hidden globals.\
**F2.38** Route agent interactions through domain services and
interaction networks.\
**F2.39** Use typed events with publishers/subscribers and controlled
processing.\
**F2.40** Agents submit decisions; services validate and execute them.\
**F2.41** Keep parameters in external, versioned configuration files
rather than hardcoding them.\
**F2.42** Keep run state and RNG seeds independent per run.\
**F2.43** Support single-run, batch-run and scenario execution modes.\
**F2.44** Profile first; optimise through vectorisation, batching and
selective parallelism.

### 5.5 Testing and quality

**F2.45** Unit tests.\
**F2.46** Integration tests.\
**F2.47** Invariant tests for accounting, population, lifecycle and
resources.\
**F2.48** Property-based testing with Hypothesis.\
**F2.49** Regression tests and reference scenarios.\
**F2.50** Statistical validation across random seeds.\
**F2.51** GitHub Actions CI.\
**F2.52** Ruff lint/format and progressive strict type checking.\
**F2.53** Document architecture, mathematical assumptions, APIs and
decisions.\
**F2.54** Versioned releases, changelogs and reproducible experiment
compatibility.

### 5.6 Data ingestion and pipelines

**F2.55** Use modular pipelines per external data source.\
**F2.56** Preserve raw source data before transformation.\
**F2.57** Record provenance: source, collection date, licence and
transformations.\
**F2.58** Make cleaning/validation reproducible.\
**F2.59** Distinguish missing, suppressed and inapplicable
observations.\
**F2.60** Harmonise geography to common IDs/boundaries.\
**F2.61** Harmonise time periods.\
**F2.62** Harmonise units.\
**F2.63** Record data-quality, confidence and uncertainty indicators.\
**F2.64** Version datasets and retain prior versions.

### 5.7 Urban data integration

**F2.65** Use versioned administrative/planning boundaries.\
**F2.66** Integrate census and demographic datasets.\
**F2.67** Integrate employment, income, industry and business
statistics.\
**F2.68** Integrate land-use, property-value/rent and construction
data.\
**F2.69** Integrate OSM and public transport data.\
**F2.70** Integrate environmental data: water, air, waste, energy and
climate.\
**F2.71** Integrate government budgets, public services, taxes and
infrastructure.\
**F2.72** Integrate RBI and other financial statistics.\
**F2.73** Use documented estimation/synthetic data for gaps.\
**F2.74** Calibrate against real observations with explicit uncertainty.

### 5.8 APIs, security, deployment and operations

**F2.75** Authenticate users and services.\
**F2.76** Use role-based access control with explicit permissions.\
**F2.77** Classify sensitive information and restrict access.\
**F2.78** Apply data minimisation, anonymisation and aggregation where
appropriate.\
**F2.79** Store secrets through environment variables/secure secret
management; never commit credentials.\
**F2.80** Use FastAPI.\
**F2.81** Use versioned/documented API schemas.\
**F2.82** Use background workers for long-running experiments/analysis.\
**F2.83** Keep APIs separate from simulation internals.\
**F2.84** Use WebSockets/SSE where live updates are useful.\
**F2.85** Use Docker for deployment.\
**F2.86** Start with local development and reproducible environment
configuration.\
**F2.87** Separate dev/test/prod configurations.\
**F2.88** Benchmark local execution before cloud/distributed compute.\
**F2.89** Track job status, progress, failure and output.\
**F2.90** Maintain structured application, simulation and financial
audit logs.\
**F2.91** Monitor CPU, RAM, database, storage and simulation
throughput.\
**F2.92** Recover simulations from consistent checkpoints.\
**F2.93** Archive completed experiments with reproducibility metadata.\
**F2.94** Document setup, deployment, recovery and troubleshooting.

## 6. F3 --- Mathematical and economic formalisation (20 decisions)

**F3.1** Use a modular system of equations, constraints, stochastic
processes and state transitions.\
**F3.2** Use discrete monthly accounting periods, continuous-valued
quantities where suitable and event-driven intraperiod changes.\
**F3.3** Use stock-flow-consistent accounting and double-entry
bookkeeping.\
**F3.4** Keep physical quantities separate from monetary valuations.\
**F3.5** Use INR reporting with explicit FX conversions for foreign
currency.\
**F3.6** Track nominal prices, real prices and aggregate price indices
separately.\
**F3.7** Use market-specific price formation; do not assume universal
equilibrium.\
**F3.8** Select heterogeneous production functions by industry
(e.g. Cobb--Douglas, CES, Leontief).\
**F3.9** Model bounded-rational consumer choice under budgets,
preferences, expectations and information constraints.\
**F3.10** Model a decentralised labour market with search, vacancies,
matching, wage offers and negotiation.\
**F3.11** Model land, residential property and commercial property
separately.\
**F3.12** Model endogenous investment/capital accumulation,
depreciation, financing constraints and construction delays.\
**F3.13** Model endogenous bank deposit creation through lending,
constrained by capital, liquidity, creditworthiness and regulation.\
**F3.14** Model monetary/fiscal transmission, government budgets, taxes,
debt and intergovernmental transfers explicitly.\
**F3.15** Keep physical environmental/resource stocks and flows separate
from monetary valuation/externality costs.\
**F3.16** Abstract the external sector through exchange rates, trade
prices, external demand and shocks.\
**F3.17** Permit market power, sticky prices, imperfect information,
capacity constraints and disequilibrium.\
**F3.18** Enforce explicit budget, resource, production, capacity and
accounting constraints.\
**F3.19** Document, configure and empirically calibrate all parameters.\
**F3.20** Prefer the simplest adequate mathematical model for each
mechanism.

## 7. F4 --- Agent behaviour and intelligence (20 decisions)

**F4.1** Individuals are autonomous primary decision-makers.\
**F4.2** Households are linked economic objects, not independent
agents.\
**F4.3** Businesses independently decide production, employment, pricing
and investment.\
**F4.4** Banks and government institutions have objectives, constraints
and decision rules.\
**F4.5** Separate agent attributes into structural, economic,
behavioural and historical attributes.\
**F4.6** Initialise heterogeneity through probabilistic parameter
distributions with justified correlations.\
**F4.7** Consumer decisions use bounded rationality, preferences,
heuristics, expectations and budgets.\
**F4.8** Business decisions consider expected profitability/demand,
costs, capacity and financing constraints.\
**F4.9** Agents have heterogeneous and incomplete information.\
**F4.10** ML has broad, governed access to individual-level information
for assessment.\
**F4.11** Use dynamic multiplex economic, labour, financial, social,
geographic and institutional networks.\
**F4.12** Agents submit decisions; simulation services validate and
execute them.\
**F4.13** Agents may evolve strategies through experience, learning and
changing circumstances.\
**F4.14** Learning must be bounded, interpretable and reproducible.\
**F4.15** ML's primary function is context-aware anomaly assessment, not
universal optimisation.\
**F4.16** Assess anomalies against plausible outcomes after accounting
for economic rules, context and stochastic variation.\
**F4.17** Distinguish ordinary randomness, unusual-but-plausible
behaviour and genuine anomalies.\
**F4.18** Positive anomalies such as innovation or exceptional growth
must not automatically be suppressed.\
**F4.19** Separate detection from intervention; intervention is
selective, bounded, logged and reversible where possible.\
**F4.20** ML cannot centrally allocate resources or override agent
autonomy; compare adaptive and non-adaptive runs.

**Important refinement to F4.19/F4.20:** ML intervention is strictly
indirect and parameter-only. ML may influence explicitly authorised
parameters that affect subsequent agent behaviour. It cannot directly
select agent actions, allocate resources, execute transactions or
overwrite submitted decisions. See Section 8.

## 8. F5 --- Simulation dynamics, calibration and validation (24 decisions)

**F5.1** Use a central monthly scheduler and event queue.\
**F5.2** Use staged execution: information update, decisions,
submission, matching/interactions, execution/settlement, event
processing and state recording.\
**F5.3** Use consistent snapshots within stages to avoid order
advantage.\
**F5.4** Use explicit validated state transitions.\
**F5.5** Enforce double-entry, accounting and financial invariants.\
**F5.6** Enforce physical resource constraints and stock-flow
relationships.\
**F5.7** Distinguish exogenous shocks from endogenous disruptions.\
**F5.8** Use independent seeded RNGs for subsystems.\
**F5.9** Run multiple seeds.\
**F5.10** Report distributions, confidence intervals and uncertainty
ranges rather than single-run predictions.\
**F5.11** Calibrate first against Bengaluru observations, then
Karnataka/India proxies, then documented synthetic assumptions for
gaps.\
**F5.12** Record parameter provenance: source, date, geography, unit,
transformation and confidence.\
**F5.13** Distinguish observed, estimated and synthetic parameters.\
**F5.14** Validate economic, behavioural, financial and environmental
components.\
**F5.15** Validate accounting identities and financial consistency.\
**F5.16** Validate empirically against observations.\
**F5.17** Validate behavioural plausibility under varied conditions.\
**F5.18** Perform sensitivity analysis.\
**F5.19** Support scenarios for policies, shocks, interventions and
model configurations.\
**F5.20** Use holdout observations for out-of-sample validation where
possible.\
**F5.21** Report at individual, household, business, institutional,
neighbourhood and city scales.\
**F5.22** Cover economic, financial, demographic, spatial, environmental
and distributional indicators.\
**F5.23** Benchmark progressively larger populations before
optimisation/distributed execution.\
**F5.24** Preserve seeds, configurations, parameter sets, datasets,
schemas and software versions.

------------------------------------------------------------------------

# Part II --- Approved consistency clarifications

## 9. Monetary representation and exact accounting

The original floating-point rupees representation is superseded.

### 9.1 Canonical representation

-   Store posted money as signed integer paise.
-   One rupee equals 100 paise.
-   Canonical display normalises paise so (0 `\leq `{=tex}P \< 100).
-   For a non-negative amount (m) paise:

\[
R=`\lfloor `{=tex}m/100`\rfloor`{=tex},`\qquad `{=tex}P=m`\bmod100`{=tex}
\]

Examples: - ₹10 and 100 paise normalises to ₹11.00. - ₹10 and 175 paise
normalises to ₹11.75. - ₹10 and 250 paise normalises to ₹12.50.

The rule applies consistently to accounts, journals, deposits, loans,
interest, wages, taxes, prices, expenditure, financial statements and FX
conversion results. Signed balances retain signed integer paise;
presentation uses a sign and normalised absolute rupees/paise.

No fractional paise may be posted.

### 9.2 Rounding

-   Use exact integer arithmetic wherever possible.
-   Retain higher precision in intermediate interest and FX
    calculations.
-   At the posting boundary, round half to even (banker's rounding) to
    the nearest paise.
-   Record the unrounded value, rounded value, method and rounding
    difference.
-   For split payments/allocations, use deterministic largest-remainder
    allocation with stable ID tie-breaking so the allocated total
    exactly equals the source amount.

### 9.3 Double-entry invariants

For every posted transaction:

\[ `\sum `{=tex}D=`\sum `{=tex}C \]

All amounts are integer paise in the account currency. Posting is
atomic. Pending transactions do not affect posted balances. Corrections
use reversal/compensating entries.

The accounting equation is:

\[ A=L+E \]

Normal balances: assets and expenses are debit-normal; liabilities,
equity and income are credit-normal. Account balances are derived from
journal entries.

### 9.4 Interest and FX

A simple interest accrual may use:

\[ I=P r`\frac{d}{B}`{=tex} \]

where principal is in paise, (r) is the annual rate, (d) is elapsed days
and (B) is the contractual day-count basis (e.g. 365 or 360). Day-count
convention, compounding frequency and rate convention must be explicit.

Accrued interest reconciliation:

\[
I\^{closing}\_{accrued}=I^{opening}*{accrued}+I\^{new}*{accrued}-I^{paid}-I\^{writtenoff}
\]

FX conversion records original amount/currency, currency precision,
rate, source/time, converted amount and rounding difference. A generic
INR conversion is:

\[
m\_{INR}=`\operatorname{round}`{=tex}(m_f`\cdot `{=tex}e`\cdot100`{=tex})
\]

with correct foreign-currency minor-unit precision and explicit rate
quotation convention. FX gains/losses are separately recorded.

## 10. Individual and household accounting

Household membership does not automatically pool member income or
assets.

Individual gross income:

\[
Y^{gross}*{i,t}=Y^{wage}*{i,t}+Y\^{business}*{i,t}+Y^{property}*{i,t}+Y^{financial}*{i,t}+Y\^{other}*{i,t}
\]

Individual disposable income:

\[ Y\^{disp}*{i,t}=Y\^{gross}*{i,t}-T\_{i,t}+TR\_{i,t} \]

A simplified individual cash budget is:

\[ C\_{i,t}+S\_{i,t}+Q\_{i,t}`\leq `{=tex}Y\^{disp}*{i,t}+B*{i,t} \]

where (C) is consumption, (S) net saving, (Q) other net
payments/contributions and (B) net borrowing/other financing inflows.
Asset sales, capital gains and debt repayments require explicit
additional terms in a full balance-sheet model.

Explicit household contributions:

\[ F\_{h,t}=`\sum`{=tex}*{i`\in `{=tex}h}a*{ih,t} \]

where (a\_{ih,t}) is a recorded contribution by member (i) to household
(h).

Shared household expenses are recorded separately from individual
purchases. Shared asset ownership uses explicit shares:

\[ `\sum`{=tex}*{i`\in `{=tex}h}`\theta`{=tex}*{ih,x}=1 \]

Membership alone does not imply ownership or liability. Household
join/leave/split/merge events preserve historical membership, ownership
and obligations.

Household disposable income may be represented as:

\[ Y\^{disp}*{h,t}=Y\^{gross}*{h,t}-T\_{h,t}+TR\_{h,t} \]

and a simplified household cash budget as:

\[ C\_{h,t}+S\_{h,t}`\leq `{=tex}Y\^{disp}\_{h,t} \]

Borrowing, asset sales and other financing flows require explicit terms.
Avoid double-counting wages and income.

## 11. Scheduler versus agent autonomy

The scheduler determines when agents receive information, submit
decisions and have interactions processed. It does not determine what
agents decide.

The general flow is:

**Agent decision → constraint/contract validation → execution.**

Services enforce feasibility, contracts, accounting and integrity. They
must not arbitrarily replace a valid agent decision with a centrally
preferred outcome.

------------------------------------------------------------------------

# Part III --- Mathematical subsystem contracts

## 12. Contract 1: Monetary representation and accounting

### 12.1 Account model

-   One currency per account.
-   Separate accounts for different currencies.
-   Five account classes: assets, liabilities, equity, income, expenses.
-   Balances derived from posted journal entries.
-   Posted entries immutable.
-   Pending entries excluded from balances.
-   Atomic posting and reversal-based correction.

### 12.2 Payment lifecycle

Separate: 1. payment instruction/initiation; 2. authorisation; 3.
clearing; 4. settlement; 5. ledger posting.

A same-bank transfer of ₹500 can be represented on the bank's books by
debiting the payer's deposit liability and crediting the recipient's
deposit liability. A cross-bank transfer additionally requires interbank
settlement assets/liabilities; central-bank reserve accounts provide the
simplified settlement mechanism.

### 12.3 Services

Separate responsibilities conceptually into transaction, ledger,
account, payment, currency and audit services. They may be implemented
incrementally, but boundaries should remain explicit.

## 13. Contract 2: Firm production and costs

A firm state includes capital, labour, land/premises, intermediate
inputs, technology/productivity, inventory, capacity and
liabilities/financing.

Candidate production functions:

**Cobb--Douglas**

\[ Q=AK^`\alpha `{=tex}L^`\beta`{=tex} \]

**Leontief**

\[ Q=`\min`{=tex}(K/a,L/b) \]

**CES**

\[
Q=A\[`\delta `{=tex}K^`\rho`{=tex}+(1-`\delta`{=tex})L^`\rho`{=tex}\]\^{1/`\rho`{=tex}},
`\qquad `{=tex}`\sigma=1`{=tex}/(1-`\rho`{=tex}) \]

These are candidates, not universal assumptions. Select by industry and
evidence. Define input/output units and ensure dimensional consistency;
the units of productivity depend on input/output units and exponents.

Production constraints:

\[ 0`\leq `{=tex}Q^{actual}`\leq `{=tex}Q^{max} \]

Input use cannot exceed available input; labour use cannot exceed
available employment.

Costs:

\[ TC=FC+VC,`\qquad `{=tex}VC=W+R+M+E+O \]

where terms represent wages, rent, materials, energy and other operating
costs. Avoid double counting.

Revenue and profit:

\[ TR=`\sum`{=tex}\_pP_pQ\^{sold}\_p,`\qquad `{=tex}`\Pi`{=tex}=TR-TC \]

Profit is distinct from cash flow. Credit sales, depreciation, interest
and taxes are separate.

Capital accumulation:

\[ K\_{t+1}=K_t+I_t-D_t \]

Construction/commissioning delays must be represented. Firms
independently decide production, input procurement, employment/wages,
prices, investment, financing and inventory.

## 14. Contract 3: Labour market

Individuals have skills, qualifications, experience, hours, reservation
wage, employment status, location/commuting, search intensity and
employment history.

Vacancies have employer, skill requirements, wage, hours, location,
contract type, position count and requirements.

\[ LF=E+U,`\qquad `{=tex}UR=U/LF \]

Unemployment excludes people outside the labour force. The rate is
undefined if (LF=0).

An aggregate matching function candidate is:

\[ M=`\mu `{=tex}U^`\alpha `{=tex}V^`\beta`{=tex} \]

Individual match score candidate:

\[ S\_{ij}=w_1S^{skill}+w_2S^{experience}+w_3S^{location}+w_4S^{wage} \]

**M2 baseline:** eligibility-first matching: 1. Check skills,
legal/contract restrictions, hours, commute and experience. 2. Score
eligible pairs, consider both worker and employer preferences, and
create an employment relation only on acceptance.

Use deterministic matching with seeded random tie-breaking. Later
versions may add bargaining. Wage formation may depend on offers,
reservation wages, bargaining power, skills/productivity, labour-market
tightness, contracts and regulation. Do not impose a universal wage
equation.

Invariants: vacancy capacity, valid employment relation, compatible jobs
unless multiple employment is allowed, contract wage consistency,
employment history and correct unemployment classification.

## 15. Contract 4: Goods market and inventory

Markets are identified by product, geography, period,
characteristics/quality and buyer/seller population.

Demand may depend on price, disposable income, budgets, preferences and
information:

\[ D\_{i,p,t}=f(P\_{p,t},Y\^{disp}*{i,t},B_i,`\mathcal `{=tex}I*{i,t})
\]

Budget constraint:

\[ `\sum`{=tex}*pP*{p,t}C\_{i,p,t}`\leq `{=tex}Y\^{available}\_{i,t} \]

Supply depends on production, inventory, demand expectations, input
costs, capacity and pricing.

Do not assume instant market clearing. Shortages may cause rationing,
queues, price changes or unmet demand. Excess supply may remain in
inventory, expire, depreciate or be discounted.

Inventory identity:

\[ Q^{produced}+I^{opening}=Q^{sold}+Q^{wasted}+I\^{closing} \]

Include purchases, intermediate use and other adjustments explicitly
where relevant.

**M2 shortage baseline:** proportional rationing:

\[ Q_i^{allocated}=Q^{available}`\frac{D_i}{\sum_kD_k}`{=tex} \]

Cap allocation by each request and allocate residual physical units
deterministically. This is an initial rule, not a universal description
of all markets.

Competitive price adjustment candidate:

\[
P\_{t+1}=P_t`\left[1+\lambda\left(\frac{D_t-S_t}{\max(S_t,\epsilon)}\right)\right]`{=tex}\]

Use bounds and apply only to suitable competitive markets. Other market
structures require different pricing rules.

### 15.1 Inventory valuation baseline

Inventory quantity reconciliation:

\[
Q^{closing}=Q^{opening}+Q^{produced}+Q^{purchased}-Q^{sold}-Q^{used}-Q\^{lost}
\]

Weighted-average cost candidate:

\[
WAC=`\frac{\text{Opening inventory value}+\text{Purchase cost}}`{=tex}
{`\text{Opening quantity}`{=tex}+`\text{Purchased quantity}`{=tex}} \]

\[ COGS=Q\^{sold}`\times `{=tex}WAC \]

Production-cost transfers, spoilage/expiry and obsolescence must be
represented explicitly. Physical inventory and financial valuation must
reconcile.

## 16. Contract 5: Banking and credit

Institution types include commercial banks, NBFIs, central bank and
other relevant financial institutions/markets.

Simplified bank balance sheet: - Assets: reserves, loans, securities,
other assets. - Liabilities: deposits, interbank/other borrowing, other
liabilities. - Equity: capital and retained earnings.

\[ Assets=Liabilities+Equity \]

Loan origination in a simplified commercial-bank model: - debit loan
asset; - credit deposit liability.

This creates a corresponding deposit; it is not necessarily a transfer
of existing funds from another depositor.

Loan balance:

\[ B\_{t+1}=B_t+L_t-R_t \]

Track principal, accrued/paid interest, arrears, restructuring, default
and recovery separately.

Expected credit loss:

\[ ECL=PD`\times `{=tex}LGD`\times `{=tex}EAD \]

Expected-loss provisioning is distinct from realised default and
recovery.

Liquidity and solvency are distinct. Policy rates, liquidity, reserve
requirements, supervision and emergency facilities transmit with delays
and heterogeneity.

Additional constraints:

\[ RWA_b=`\sum`{=tex}*k w_kA*{b,k} \]

\[ CAR_b=E\^{reg}\_b/RWA_b \]

\[ LiquidityRatio_b=H_b/NCO_b \]

\[ R_b`\geq `{=tex}r_bD_b \]

Capital adequacy, liquidity and reserve requirements are separate
constraints. Thresholds and definitions must be configured for the
applicable modelled regime and period, not assumed universal.

Credit allocation is a bank's risk-adjusted expected-profit decision
subject to capital, liquidity, risk, regulation and borrower demand.
Defaults, interbank exposures, withdrawals, asset-price declines and
funding disruptions can propagate distress.

## 17. Contract 6: Government and fiscal accounting

Represent central, Karnataka state and Bengaluru metropolitan/local
governments and authorities separately where relevant.

Revenue:

\[
R=T^{income}+T^{corporate}+T^{consumption}+T^{property}+R^{fees}+R^{other}
\]

Expenditure:

\[ G=G^{recurrent}+G^{capital}+G\^{transfer} \]

Fiscal balance:

\[ FB=R-G \]

Deficit is (G-R).

Debt:

\[ Debt\_{t+1}=Debt_t+Borrowing_t-PrincipalRepayment_t \]

Interest expense is separate.

Intergovernmental transfers are expenditure for the sender and revenue
for the receiver, matched to the same event; they are not new aggregate
output. Distinguish approved budgets from actuals, tax liability from
collection, revenue from transfers, legal deductions from evasion, and
capital expenditure from commissioned productive infrastructure.
Spending does not instantaneously create usable infrastructure.

## 18. Contract 7: Geography, land, transport and resources

Store coordinates in WGS84, but do not calculate metric distances or
areas directly from angular coordinates. Use suitable projected
coordinate systems or geodesic calculations and record the CRS used for
derived spatial calculations.

Generalised travel cost:

\[ C\_{ij}=f(d\_{ij},T\_{ij},F\_{ij},A\_{ij}) \]

Residential location utility candidate:

\[
U\_{ih}=`\theta`{=tex}\_1Acc_h-`\theta`{=tex}\_2Rent_h-`\theta`{=tex}*3CommuteCost*{ih}
+`\theta`{=tex}*4Amenities_h+`\theta`{=tex}*5Preference*{ih}+`\epsilon`{=tex}*{ih}
\]

Choice probability candidate:

\[ P(i`\to `{=tex}h)=`\frac{e^{U_{ih}}}{\sum_ke^{U_{ik}}}`{=tex} \]

Subject to affordability, availability, household constraints and moving
costs.

Property value:

\[ V^{property}=V^{land}+V\^{structure} \]

Land is not depreciated like a structure. Construction is constrained by
capacity, finance, permits and land; investment, permits, progress and
commissioning are separate.

Physical resource stock-flow:

\[ S\_{r,z,t+1}=S\_{r,z,t}+I\_{r,z,t}-O\_{r,z,t} \]

Apply to water, energy, fuel, waste, land and pollutants as appropriate.
Scarcity requires an explicit mechanism: rationing, queue, price,
import, emergency supply or restriction.

Infrastructure capacity:

\[
Capacity\_{k,t+1}=Capacity\_{k,t}+CommissionedCapacity\_{k,t}-RetiredCapacity\_{k,t}
\]

Maintenance, degradation, failure and expansion affect capacity.
Environmental damage is represented physically and its monetary
valuation kept separate.

Accessibility candidate:

\[
GC\_{ijm}=`\alpha`{=tex}*mT*{ijm}+`\beta`{=tex}*mC*{ijm}+`\gamma`{=tex}*mD*{ijm}
\]

\[ Acc_i=`\sum`{=tex}*jO_je\^{-`\lambda `{=tex}GC*{ij}} \]

The coefficients and decay parameter require calibration.

## 19. Contract 8: Scheduler and event semantics

The model uses a hybrid monthly/event-driven temporal architecture.
Every state-changing event has a logical timestamp. Events that are
genuinely simultaneous are processed as a batch or under explicitly
documented simultaneous-processing semantics.

Each event has: - unique ID; - logical timestamp; - type and origin; -
inputs; - priority/ordering rule; - status; - result.

Sequential event order is:

\[ (timestamp, priority, event_id) \]

Monthly pipeline: 1. Begin month. 2. Update information and
expectations. 3. Agents formulate decisions. 4. Agents submit decisions.
5. Validate decisions against constraints/contracts. 6. Execute market
and institutional interactions. 7. Process scheduled events. 8. Settle
and post transactions. 9. Update stocks and states. 10. Check
invariants. 11. Monthly close and report. 12. Advance to next month.

Use consistent snapshots within decision stages to avoid order
advantage. Seeded tie-breaking is used only where it is part of the
model. Event statuses include scheduled, pending, executed, rejected,
expired and cancelled. A failed event must not leave partial changes.

Monthly close reconciles accounting, physical flows and indicators, and
records checkpoints, seeds and configuration.

## 20. Contract 9: ML anomaly assessment and parameter-only intervention

This is a governing constraint, not an optional implementation detail.

### 20.1 Role

ML is a system-wide observer and contextual assessor. It can examine
broad governed information, including individual-level behaviour, to
assess whether outcomes are ordinary randomness, unusual-but-plausible
behaviour or genuine anomalies.

ML is not a universal optimiser, central planner or direct agent
controller.

### 20.2 Permitted intervention

ML intervention is **indirect and parameter-only**. It may recommend or
apply a bounded change to an explicitly authorised parameter, which may
influence subsequent agent behaviour.

Permitted parameter classes may include: - behavioural parameters such
as preferences, heuristics or response sensitivity; - information
quality, uncertainty or availability; - expectation
formation/updating; - learning rates and adaptation mechanisms; -
authorised institutional response mechanisms; - relevant
environmental/model mechanism parameters.

This list is a candidate classification. The exact parameter catalogue
and permissions must be defined before enabling intervention.

### 20.3 Forbidden direct intervention

ML must not: - choose or overwrite an agent's action; - directly
allocate resources; - directly set production, consumption, employment
or investment decisions; - execute or alter financial transactions; -
alter journal entries, account balances or accounting identities; -
alter physical feasibility constraints; - rewrite historical records; -
alter ownership, contracts or legal obligations; - replace an agent's
submitted decision with an ML-preferred decision.

### 20.4 Intervention pipeline

1.  Observe system-wide information and behaviour.
2.  Assess an anomaly in context, including rules, constraints and
    stochastic variation.
3.  Identify a relevant authorised parameter/mechanism.
4.  Recommend or apply a bounded parameter adjustment.
5.  Agents independently make subsequent decisions under the changed
    conditions.
6.  Measure outcomes and evaluate the intervention.

A candidate bounded update is:

\[
`\theta`{=tex}\^{new}\_{t+1}=`\operatorname{clip}`{=tex}(`\theta`{=tex}*t+`\Delta`{=tex}`\theta`{=tex}*t,`\theta`{=tex}*{min},`\theta`{=tex}*{max})
\]

subject to:

\[
\|`\Delta`{=tex}`\theta`{=tex}*t\|`\leq`{=tex}`\Delta`{=tex}`\theta`{=tex}*{max}
\]

### 20.5 Governance and audit

Every intervention record must include: - parameter ID and definition; -
previous and new values; - evidence/reason; - model/version used; -
timestamp; - affected entity/population scope; - allowed bounds and
maximum adjustment; - authorisation; - duration or review condition; -
evaluation outcome; - reversal record where possible.

Keep detection separate from intervention. Positive anomalies such as
innovation or exceptional growth must not automatically be suppressed.
Interventions must be selective, bounded, interpretable, logged and
reversible where possible. Evaluate adaptive and non-adaptive runs using
matched conditions and multiple seeds. Distinguish the direct parameter
change from downstream agent-driven effects.

## 21. Contract 10: Calibration, validation and experiments

### 21.1 Parameter registry

Each parameter should record: - stable parameter ID; - definition; -
unit; - valid domain/range; - initial/configured value; -
provenance/source; - geography and time period; -
uncertainty/confidence; - observed, estimated or synthetic status; -
version.

Calibration hierarchy: 1. Bengaluru observations; 2. Karnataka/India
proxies; 3. documented synthetic assumptions for gaps.

Never present a proxy or synthetic value as a Bengaluru observation.

### 21.2 Calibration

A generic calibration objective is:

\[
`\hat`{=tex}`\theta`{=tex}=`\arg`{=tex}`\min`{=tex}\_{`\theta`{=tex}`\in`{=tex}`\Theta`{=tex}}L(y,f(`\theta`{=tex}))
\]

Choose a loss function appropriate to the target. Document
identifiability limitations and parameter uncertainty; do not imply that
a fitted parameter is uniquely identified when it is not.

### 21.3 Verification and validation

Verification asks whether the implementation correctly follows the
specification. Validation asks whether the model is an adequate
representation for its intended purpose. They are distinct.

Validate: - demographics; - employment; - income and expenditure; -
business activity; - prices and rents; - land and construction; -
transport/accessibility; - finance; - government; - environment.

Use component tests, accounting checks, empirical comparisons,
behavioural plausibility tests, sensitivity analysis and holdout
observations where possible.

### 21.4 Sensitivity and multi-run reporting

Local elasticity-style sensitivity:

\[
S_i=`\left`{=tex}(`\frac{\partial Y}{\partial\theta_i}`{=tex}`\right`{=tex})`\left`{=tex}(`\frac{\theta_i}{Y}`{=tex}`\right`{=tex})
\]

Use global sensitivity methods where nonlinear interactions matter.

Run multiple seeds. Report appropriate mean, median, standard deviation,
quantiles, uncertainty intervals and outcome probabilities. Confidence
intervals should be used only when their interpretation and assumptions
are justified.

### 21.5 Experiments

An experiment record includes: - experiment ID; - model/software
version; - initial state; - scenario; - parameters; - datasets; - random
seeds; - execution configuration; - results; - validation status.

Matched-seed comparison:

\[ `\Delta`{=tex}^{(s)}=Y_T^{(s)}-Y_C\^{(s)} \]

This improves paired comparison but is not automatically a causal
estimate unless the experiment controls the relevant differences.

### 21.6 Outputs and aggregation

Report at individual, household, business, institutional, neighbourhood
and city scales. Cover economic, financial, demographic, spatial,
environmental and distributional indicators.

Aggregation must use the correct weighting. For example:

\[ UR\_{city}=`\frac{\sum_n U_n}{\sum_n LF_n}`{=tex} \]

Do not take an unweighted average of neighbourhood unemployment rates to
obtain the city rate. Keep totals, means, medians, per-capita values and
rates distinct. Report geographic and distributional disparities.

------------------------------------------------------------------------

# Part IV --- System-wide invariants and interfaces

## 22. Cross-domain reconciliation

The following relationships must reconcile across modules:

  -----------------------------------------------------------------------
  Domain relationship                 Required consistency
  ----------------------------------- -----------------------------------
  Labour ↔ individuals                Employment status, hours, wages and
                                      employment history agree

  Labour ↔ firms                      Firm employment and wage costs
                                      agree with employment
                                      contracts/payments

  Individuals ↔ households            Contributions, membership and
                                      shared expenditure are explicit

  Firms ↔ inventory                   Production, purchases, sales, use,
                                      loss and closing stock reconcile

  Firms ↔ goods markets               Sales do not exceed available
                                      supply; revenue reconciles to
                                      transactions

  Goods markets ↔ buyers              Purchases reconcile with buyer
                                      expenditure and budget constraints

  Banking ↔ loans/deposits            Loan assets, deposit liabilities,
                                      repayments and interest reconcile

  Banking ↔ settlement                Interbank and reserve settlement
                                      records reconcile

  Government ↔ taxes/transfers        Assessment, collection, payment and
                                      transfer records reconcile

  Government ↔ infrastructure         Capital expenditure is distinct
                                      from commissioned capacity

  Geography ↔ markets                 Spatially feasible access and
                                      travel constraints are respected

  Environment ↔ production            Physical resource use cannot exceed
                                      available/authorised supply

  ML ↔ agents                         ML affects only authorised
                                      parameters; agents choose
                                      subsequent actions

  Scheduler ↔ all domains             Event ordering, timestamps and
                                      monthly close remain consistent
  -----------------------------------------------------------------------

## 23. Global invariant classes

1.  **Financial conservation:** journal entries balance; accounts and
    balance sheets reconcile.
2.  **Physical conservation:** inventories and resource stocks reconcile
    with inflows, outflows and losses.
3.  **Institutional consistency:** contracts, ownership, permissions and
    institutional states are respected.
4.  **Temporal consistency:** events have valid timestamps and state
    transitions; monthly close includes applicable events.
5.  **Agent autonomy:** the scheduler and ML do not directly replace
    agent decisions.
6.  **Spatial consistency:** coordinate systems, distances, boundaries
    and accessibility calculations are valid.
7.  **Reproducibility:** run seeds, configuration, software and data
    versions are recorded.

## 24. Module boundaries and responsibilities

The initial architecture should keep these responsibilities distinct:

-   **Agent domain:** individual identity, attributes, lifecycle and
    decision proposals.
-   **Household domain:** membership, contributions, shared expenditure,
    assets and obligations.
-   **Firm domain:** production, employment demand, inventory, pricing,
    investment and finance requests.
-   **Market domain:** matching, trade, rationing, price formation and
    unmet demand.
-   **Finance domain:** accounts, ledger, payments, loans, deposits,
    settlement and risk.
-   **Government domain:** taxes, transfers, budgets, debt, public
    services and infrastructure.
-   **Geography domain:** coordinates, zones, networks, land, travel and
    accessibility.
-   **Environment domain:** physical resources, emissions, waste and
    infrastructure/environmental constraints.
-   **Scheduler/event domain:** timing, ordering, snapshots, event
    lifecycle and transactional execution.
-   **ML/assessment domain:** anomaly assessment, authorised parameter
    proposals/interventions, audit and evaluation.
-   **Experiment/analytics domain:** run configuration, seeds, metrics,
    calibration, validation and outputs.

Agents submit proposals. Domain services validate and execute them.
Modules communicate through explicit interfaces, typed events and
documented contracts rather than hidden global state.

------------------------------------------------------------------------

# Part V --- M1 stage structure and M2 transition

## 25. M1 stages

The precise historical naming of all earlier M1 sub-stages was not
preserved. The following is the consolidated working structure used for
this specification; it should not be misrepresented as a verbatim
recovery of earlier labels.

-   **M1.1 --- Foundational decision register:** F1--F5, 208 decisions.
-   **M1.2 --- Consistency clarifications and subsystem contracts:**
    monetary precision, household accounting, autonomy, hybrid time,
    production dimensions, budgets and geographic measurement.
-   **M1.3 --- System closure:** banking, fiscal, spatial, environmental
    and ML parameter-intervention rules.
-   **M1.4 --- Calibration, validation and experiments:** parameter
    provenance, calibration, sensitivity, multi-seed analysis and output
    aggregation.
-   **M1.5 --- Global consistency and freeze:** cross-domain
    reconciliation, global invariants and M2 entry criteria.

## 26. M1 freeze criteria

M1 is considered frozen at baseline specification level when: - F1--F5
decisions are preserved; - approved clarifications are incorporated; -
monetary representation and rounding are unambiguous; - household and
individual accounting are distinct; - scheduler and agent autonomy are
distinguished; - ML parameter-only intervention is explicit; - subsystem
equations and constraints are documented; - cross-domain invariants are
defined; - open calibration values are identified rather than
invented; - M2 scope is bounded.

Changes after freeze should be recorded as explicit decision revisions,
with rationale and affected sections. A freeze does not prohibit future
refinement when evidence or implementation reveals a genuine problem.

## 27. M2 implementation plan

### 27.1 First implementation milestone: accounting core

Implement and test: - integer-paise money type/helpers; - account types
and normal balances; - journal entries and transactions; - atomic
posting; - pending versus posted status; - reversal/compensating
entries; - derived balances; - accounting invariants; - deterministic
rounding and allocation utilities.

Do not begin with a complex banking system. Establish a correct minimal
ledger first.

### 27.2 Second milestone: deterministic scheduler

Implement: - monthly clock; - event queue; - event lifecycle/status; -
deterministic ordering; - seeded subsystem RNGs; - staged execution; -
state snapshots; - transactional event application/rollback; - monthly
close and invariant checks.

### 27.3 Third milestone: minimal economy

Add: - individuals; - household membership and explicit contributions; -
approximately 10 firms; - employment relationships and vacancies; -
simple production and inventory; - labour matching; - goods-market
demand/supply and shortage handling; - transaction-backed income,
expenditure and wages.

### 27.4 Fourth milestone: 12-month run and metrics

Run approximately 100 individuals and 10 firms for 12 monthly periods
using synthetic initial data. Produce: - population and employment
metrics; - household income/consumption/saving metrics; - firm
production, sales, inventory and profit metrics; - market unmet-demand
metrics; - accounting reconciliation results; - reproducibility
metadata.

### 27.5 M2 acceptance criteria

M2 is acceptable when: 1. A run can be reproduced from recorded
configuration and seeds. 2. Every posted monetary transaction balances
exactly in integer paise. 3. Account balances are derived from the
ledger. 4. Household membership does not silently pool income or
ownership. 5. Firm production and inventory obey physical constraints.
6. Employment relationships and wages reconcile. 7. Goods purchases
reconcile to sales, inventory and expenditure. 8. Budgets and
feasibility constraints are enforced. 9. Failed events do not leave
partial state changes. 10. Monthly close runs invariant checks and
produces metrics. 11. Tests cover core accounting, scheduler and domain
invariants.

------------------------------------------------------------------------

# Part VI --- Repository and Codex guidance

## 28. Recommended repository placement

Place this file at:

`docs/M1_SPECIFICATION.md`

Recommended project structure:

``` text
UrbanSim/
├── AGENTS.md
├── README.md
├── pyproject.toml
├── docs/
│   ├── PROJECT_OVERVIEW.md
│   └── M1_SPECIFICATION.md
├── src/
│   └── urbansim/
└── tests/
```

## 29. Instructions for Codex

Before implementing M2, read: 1. `AGENTS.md`; 2. `README.md`; 3.
`docs/PROJECT_OVERVIEW.md`; 4. `docs/M1_SPECIFICATION.md`.

Treat the M1 specification as the authoritative model baseline. Do not
silently alter decisions. If implementation exposes a contradiction or
missing detail: - identify the exact affected decision/contract; -
explain the conflict; - propose a minimal resolution; - record the
change in the decision log/specification; - add tests for the revised
invariant.

Implementation rules: - preserve integer-paise accounting; - never use
binary floating point for posted money; - keep posted journal history
immutable; - use deterministic, recorded rounding and allocation; -
preserve individual/household accounting separation; - keep the
scheduler separate from agent decision logic; - enforce ML's indirect,
parameter-only authority; - keep calibration values configurable and
label synthetic values; - implement incrementally and test each
milestone; - profile before introducing parallelism or complex
infrastructure; - do not install all future dependencies at once; - do
not claim empirical validation without actual data and tests.

## 30. Known data-source candidates

These are candidate sources to investigate, not a claim that their data
have already been acquired, licensed, cleaned or validated:

-   IISc Bengaluru Urban Information System:
    https://wgbis.ces.iisc.ac.in/sdss/BUiS/
-   OpenCity: https://data.opencity.in/
-   OpenStreetMap: https://www.openstreetmap.org/
-   Census of India: https://censusindia.gov.in/
-   RBI Database on Indian Economy: https://data.rbi.org.in/
-   World Bank Data: https://data.worldbank.org/

Verify current administrative boundaries and applicable geography
versions. Do not blindly assume older BBMP boundaries represent the
correct current study area.

## 31. Technology progression

Current foundation: - Python 3.13; - NumPy, Pandas, SciPy, Matplotlib; -
pytest; - Git/GitHub; - VS Code.

Introduce progressively when justified: - JupyterLab; - GeoPandas; -
OSMnx; - NetworkX; - scikit-learn; - PostgreSQL/PostGIS; -
SQLAlchemy/Alembic; - FastAPI; - Streamlit; - Docker; - GitHub Actions.

The M2 prototype should not require the entire eventual stack.

------------------------------------------------------------------------

## 32. Decision provenance and revision note

This document consolidates the M1 decision baseline and approved
clarifications available in the project discussion. It preserves the
original F1--F5 numbering, except that F1.9 is explicitly revised to
integer paise. F4.19/F4.20 are refined by the approved ML parameter-only
intervention rule.

The mathematical contracts and baseline mechanisms are design
specifications, not empirical findings. The initial M2 mechanisms
(including proportional shortage rationing, eligibility-first matching,
weighted-average inventory costing and bounded competitive price
adjustment) are implementation baselines to be tested and revised when
appropriate.

No final empirical coefficients are asserted here. No claim is made that
the repository has already been modified by this document's creation.
The user should place the file at the path in Section 28 and commit it
through the project's normal Git workflow.
