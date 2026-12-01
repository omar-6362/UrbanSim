# 30-slide content plan

For every visual recommendation, see `Diagrams_and_Visuals/ASSET_INDEX.md`. Speaker notes are prompts for narration, not extra claims.

## 1. UrbanSim: a city economy made executable
**Purpose:** Introduce the project. **Key information:** UrbanSim is a synthetic agent-based urban economic simulation platform, initially motivated by Bengaluru; the current runnable core models a semi-open economy without Bengaluru calibration or geography. **Technical detail:** Python 3.13; monthly execution. **Visual:** restrained title illustration or architecture thumbnail. **Speaker notes:** Separate the long-term platform vision from the implemented economic core from the outset.

## 2. Why model an urban economy this way?
**Purpose:** Explain the motivation. **Key information:** Aggregate indicators can hide who earns, spends, hires, produces, holds claims, or faces constraints. Explicit agent interactions make those mechanisms inspectable. **Technical detail:** This is an explanatory modeling approach, not a claim of predictive accuracy. **Visual:** aggregate statistic contrasted with a small network of actors. **Notes:** The benefit is traceable interactions; the cost is explicit assumptions and more state.

## 3. Problem statement and objectives
**Purpose:** State what is being built. **Key information:** Build a reproducible, auditable simulation of household/individual, firm, institutional and external-sector flows; test accounting and stock-flow rules; create a foundation for later spatial and adaptive work. **Technical detail:** Synthetic initialization, configurable assumptions, deterministic seeds. **Visual:** objective ladder from core economy to future capabilities. **Notes:** Do not state that the model answers real Bengaluru policy questions today.

## 4. Agent-based economic modeling in one picture
**Purpose:** Explain the paradigm. **Key information:** Individuals make bounded labor and consumption choices; firms hire and produce; markets allocate; institutions execute rules. Repeated local interactions form aggregate monthly outcomes. **Technical detail:** The scheduler controls when; domain decision rules control what. **Visual:** household-worker-firm-market loop. **Notes:** This implementation is rule-based; it is not currently ML-driven.

## 5. Scope and maturity
**Purpose:** Establish project status. **Key information:** M0–M3 complete; M2 is the small synthetic 12-month economy; M3 adds semi-open institutional domains. M4 geospatial integration is planned next. M5–M7 are later planned milestones; their detailed mapping is not specified in the materials reviewed. **Technical detail:** M3 is not empirically calibrated. **Visual:** status timeline, completed foundation through M3 and planned milestones beyond. **Notes:** This status follows the project framing supplied for the presentation task; do not infer unprovided roadmap detail.

## 6. System architecture: compact simulation core
**Purpose:** Show modules and boundaries. **Key information:** Economy model/config/state; domain logic for labor, production, markets, banking, government and trade; Ledger; event transaction boundary; monthly scheduler; metrics. Proposal/state-effect modules exist as separate infrastructure but are not the active minimal-economy posting path. **Technical detail:** `src/urbansim/economy`, `finance`, `simulation`. **Visual:** `architecture.mmd`. **Notes:** External future layers in project vision are not all implemented.

## 7. Economic entities and relationships
**Purpose:** Make actors concrete. **Key information:** Individuals belong to time-bounded household memberships without automatic pooling; firms employ individuals and hold inventory; bank has deposits/loans/reserves; government taxes/spends/borrows; one aggregate external sector records trade. **Technical detail:** UUID identities, account references, employment/vacancy links, debt-holder records. **Visual:** `entities.mmd`. **Notes:** Household is an associated entity, not an automatic substitute decision-maker.

## 8. The money model: cash, deposits and claims
**Purpose:** Clarify distinctions. **Key information:** M2 cash accounts and M3 bank deposit accounts are different claims; a deposit is holder asset/bank liability; a firm loan is bank asset/borrower liability. Government operational cash and treasury deposit remain distinct. **Technical detail:** Domestic Ledger uses INR paise; foreign settlement positions are outside it. **Visual:** `money_flows.mmd`. **Notes:** Never imply every physical trade value is a domestic Ledger cash flow.

## 9. Double-entry accounting and Ledger
**Purpose:** Explain financial auditability. **Key information:** Immutable journal transactions contain debit/credit lines; postings must balance; balances are derived from posted journals. Asset/expense normal debit; liability/equity/income normal credit. **Technical detail:** integer paise; atomic posting; reversals are new linked entries. **Visual:** `ledger.mmd`. **Notes:** A balanced journal does not by itself prove inventory or entity-level reconciliation.

## 10. Scheduler, events and monthly close
**Purpose:** Explain time and event sequence. **Key information:** Monthly stages sequence decisions, validation, market/institution interactions, events, settlement, state updates, invariants, close and advance. Scheduled events order by timestamp, priority and event ID; snapshots and RNG streams support reproducibility. **Technical detail:** Exact first-of-month events belong to that period. **Visual:** `lifecycle.mmd`. **Notes:** Stage rollback and event atomicity have bounded in-memory guarantees, not durable recovery.

## 11. Event transactions: money and state together
**Purpose:** Explain M2 event safety. **Key information:** A prepared candidate state and optional journal are validated and committed through `EconomicEventTransaction`; failure before commit preserves state and Ledger. **Technical detail:** One StateCell and one Ledger in one process; callbacks must be pure; no database or crash-safe guarantee. **Visual:** preparation → validation → Ledger post → state replacement. **Notes:** M2 does not roll back all prior successful events in a month.

## 12. Households and individual autonomy
**Purpose:** Explain household model carefully. **Key information:** Individuals retain cash, income, preferences and decisions; households record memberships, explicit contributions and any specified shared expense relationship. Membership does not pool funds or ownership. **Technical detail:** M2 default contribution is zero; shared expense execution is limited/deferred. **Visual:** individual accounts attached to household record, separate wallets. **Notes:** Avoid saying households jointly optimize consumption.

## 13. Employment and labor matching
**Purpose:** Describe job formation. **Key information:** Vacancies specify firm, skill, hours and wage offer; individual eligibility and reservation-wage acceptance precede firm ranking; seeded tie-breaking resolves ties; accepted validated matches create employment. **Technical detail:** No general labor-market calibration or multiple job/termination model in M2 baseline. **Visual:** two-sided matching flow. **Notes:** Wage offers and parameters are synthetic/configured.

## 14. Production, inventory and sales
**Purpose:** Explain physical economy. **Key information:** Firm output uses effective employed hours and fixed labor recipe, bounded by capacity; inventory is a physical unit stock; market sales consume it; proportional allocation handles shortage. **Technical detail:** M2 has one citywide staple product and no material inputs or monetary inventory valuation. **Visual:** stock-flow equation. **Notes:** Do not conflate nominal sales receipts with produced quantity.

## 15. Demand, affordability and rationing
**Purpose:** Show market interaction. **Key information:** Preferred demand is bounded by each person’s spendable cash at the applicable price; affordable requests are allocated proportionally against available supply; only paid units count as consumption/sales. **Technical detail:** Largest remainder plus UUID tie-break yields integer allocation. **Visual:** demand bars, supply bar, allocation. **Notes:** Unmet demand is meaningful; no instantaneous market clearing.

## 16. M2 baseline: twelve synthetic months
**Purpose:** Summarize the completed foundation. **Key information:** Default configuration uses 100 individuals, 10 firms, 12 months, a single fixed-price market and synthetic initial balances. **Technical detail:** Stable UUID5 IDs and subsystem RNGs; provenance and config fingerprint in monthly close. **Visual:** chart from small-run demo clearly labeled or screenshot placeholder. **Notes:** Do not substitute the compact chart’s counts for the default configuration.

## 17. Banking: deposits, reserves and loans
**Purpose:** Introduce M3 bank. **Key information:** One representative commercial bank; deposits for permitted holders; firm-only loans; loan origination creates matched bank loan asset/deposit liability and borrower deposit asset/loan liability. **Technical detail:** Reserve liquidity and balance-sheet solvency are distinct checks; terms configurable. **Visual:** `banking.mmd`. **Notes:** No household consumer credit, central bank, interbank market or multiple banks.

## 18. Credit lifecycle and constraints
**Purpose:** Explain lending discipline. **Key information:** Configured credit limit/affordability and reserve safeguards govern loans; principal, accrued interest, paid interest, arrears, default and recovery are separately represented. **Technical detail:** Scheduled installment and interest computations use configured rates/day-count and integer paise rounding records. **Visual:** loan lifecycle. **Notes:** These are model rules, not a real credit score or risk model.

## 19. Government: taxes, purchases, transfers and debt
**Purpose:** Explain fiscal domain. **Key information:** Wage-tax assessment differs from collection; government purchases and household transfers are distinct; government borrows from domestic debt holders and services principal/interest separately; corporate profit tax is deferred. **Technical detail:** Government cash is operational; treasury deposit separate. **Visual:** `government.mmd`. **Notes:** Purchases are non-market procurement and do not automatically create output or inventory flows.

## 20. Dynamic domestic prices
**Purpose:** Describe M3 price rule. **Key information:** Current price uses completed prior-month market observation; excess demand pushes up, excess supply down; bounds and paise rounding configured; initial price is real-price reference. **Technical detail:** P(t+1)=P(t)[1+λ((D−S)/max(S,ε))], bounded and rounded. **Visual:** equation + monthly timeline. **Notes:** No aggregate index with one good; no same-month trade-price loop.

## 21. External trade without a full FX market
**Purpose:** Explain semi-open extension. **Key information:** One aggregate external sector; imports respond to demand and external availability; exports limited by domestic production stock and external demand. Physical quantities and converted values are separate. **Technical detail:** Foreign settlement position is external record; domestic Ledger records only actual domestic movements. **Visual:** `trade_and_settlement.mmd`. **Notes:** Export records do not create domestic money; no foreign agents/full multicurrency ledger.

## 22. Economic shocks: intentionally lightweight
**Purpose:** Show exogenous scenarios. **Key information:** Demand shocks up/down; supply shocks reduce production/available supply; financial availability shocks reduce configured spendable funds without changing Ledger cash. All have targets, magnitude, start and duration; overlap deterministic. **Technical detail:** Productivity and input/import-price shocks deferred. **Visual:** three channels entering monthly pipeline. **Notes:** No random crisis engine, hidden cascades or complex recovery.

## 23. Cross-domain monthly flow
**Purpose:** Demonstrate integration. **Key information:** Beginning information update applies prior market price observation and active shocks; decisions and production; current price market demand/trade; domestic settlements; banking/government events; state invariants and monthly close. **Technical detail:** Exact order is drawn from actual simulation stage handlers; avoid claiming all items share one all-or-nothing month transaction. **Visual:** `lifecycle.mmd` plus domain lanes. **Notes:** Events can commit individually; failures retain retryable outcomes.

## 24. Reproducibility and provenance
**Purpose:** Explain repeatable runs. **Key information:** Config, version, seed, stable IDs, RNG streams and close snapshots/history are recorded; identical configurations and seeds are expected to reproduce. **Technical detail:** Different seeds may change synthetic initialization/tie outcomes; no statistical inference from one run. **Visual:** two identical seeded run traces. **Notes:** The completion validation says seed-matched runs were compared; present as recorded evidence.

## 25. Validation evidence
**Purpose:** Report tests honestly. **Key information:** Recorded M3 completion result: 168 tests passed. Coverage spans Ledger/money, event transaction, scheduler, economy, bank, government, M3 accounting contracts, trade, shocks and integration. **Technical detail:** Tests validate internal implementation contracts, not empirical validity or performance at 10,000 agents. **Visual:** test domains grid. **Notes:** State the test result is recorded acceptance evidence, not freshly rerun in package preparation.

## 26. What the model does not establish
**Purpose:** Prevent overclaim. **Key information:** No Bengaluru empirical calibration; no evidence of causal policy effects; no household pooled budget; no corporate tax; simplified one-good production/markets; in-memory event atomicity only; no crash-safe persistence. **Technical detail:** Project target scale 10,000+ is aspirational and not benchmarked. **Visual:** “current core / future directions” two-column. **Notes:** Limitations are part of model transparency.

## 27. Roadmap: completed foundation
**Purpose:** Show documented progression. **Key information:** M0–M3 completed per project status supplied: foundation/planning (exact M0 title not located), M1 specification/model contracts, M2 deterministic accounting/scheduler/minimal economy/12-month metrics, M3 semi-open banking/government/prices/trade/shocks. **Technical detail:** M1 §27 itself specifies M2 implementation sequence. **Visual:** completed timeline. **Notes:** M0’s exact scope/title is not specified in current tracked documentation; do not fabricate detail.

## 28. M4: geospatial integration is next
**Purpose:** Introduce near-term future. **Key information:** M4 is the planned/current next milestone, with geospatial integration as its next development direction. M1 and project overview identify candidate themes: administrative boundaries, roads, buildings/land use, locations, accessibility/connectivity. **Technical detail:** Candidate datasets in M1 §30 include IISc BUiS, OpenCity, OSM, Census of India; acquisition/licensing/version validation should be handled as this work is scoped. **Visual:** blank schematic spatial layers, labeled conceptual/not actual map. **Notes:** Do not show a fabricated Bengaluru choropleth.

## 29. M5–M7: planned, details to confirm
**Purpose:** Leave room for future roadmap without invention. **Key information:** The inspected repository names future ML/adaptive behavior, experimentation/interface, analytics and data management ambitions, but does not provide an authoritative M5, M6 and M7 mapping or acceptance criteria. **Technical detail:** Do not assign these capabilities to a particular milestone. **Visual:** dashed future placeholders, labels “scope not verified.” **Notes:** Confirm source roadmap before turning placeholders into commitments.

## 30. Closing: transparent core, disciplined extension
**Purpose:** Close with takeaway. **Key information:** UrbanSim now has a tested synthetic economy core and explicit monetary/physical accounting; next work should integrate real spatial context only after scope/data governance are defined. **Technical detail:** Preserve determinism, accounting, traceability, and agent autonomy as features grow. **Visual:** architecture path from M0–M3 to verified future work. **Notes:** Summarize what is demonstrated versus what remains ambition.
