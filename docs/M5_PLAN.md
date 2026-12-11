# M5 plan — Adaptive agents / ML

**Status:** Complete. M5.1, M5.2, and M5.4 are implemented; M5.3 is complete with an ML NO-GO decision.

## Objective

Introduce a small, reproducible path from the existing initialized simulation entities and M4 spatial references to selective, bounded changes in an agent-specific behavioral parameter. Keep agent decisions inside the existing economic decision rules. Use a deterministic rule as the first baseline and add ML only when a defined task needs it and a measured comparison supports it.

M5 follows the project [roadmap](ROADMAP.md). The [M1 specification](M1_SPECIFICATION.md) remains authoritative for model assumptions, module boundaries, scheduler timing, agent autonomy, and ML governance. This plan does not revise M0–M4.

## Existing baseline and assumptions

- M2 initializes individuals, households, firms, and their economic state deterministically from configuration and seed. The M2 decision and accounting behavior is the non-adaptive comparison baseline.
- M4 supplies provisional spatial data and an optional UUID-keyed `EntityLocationReference` held outside economic entities. Its accepted first M5 task is to associate existing individuals or households with explicit ward, building, or road-node references.
- M4 geography does not create agents or infer population, occupancy, or economic activity. Location references do not currently change economic decisions.
- M1 permits only indirect, parameter-only ML influence. It requires explicit authorization, bounds, adjustment limits, traceability, and comparison of adaptive and non-adaptive runs. The eligible parameter catalogue is still to be selected; no parameter or numeric bounds are established by this plan.

## Scope

M5 will:

- Associate only already initialized individual or household UUIDs with valid optional M4 spatial references. Keep spatial state in the geography domain or a separate reference passed through an explicit interface.
- Identify at most one initial behavioral parameter for a focused pilot, after documenting its meaning, decision-rule use, units, provenance, allowable range, and reason to adapt it. Do not presume every agent has an update or every parameter is eligible.
- Define a bounded adaptation contract with a deterministic rule-based baseline, an explicit update point before subsequent agent decisions, per-entity audit records, and an adaptive-off control mode.
- Evaluate matched adaptive and non-adaptive runs with the same initial state, configuration, spatial inputs, and seeds. Separate parameter changes from downstream agent-selected actions and economic outcomes.
- Evaluate a narrowly scoped ML use case against the deterministic baseline. Integrate a model only if the task, governed inputs, and comparative evidence justify it. If the deterministic rule is adequate, record that result and keep the pilot rule-based.

## Boundaries

M5 does not create or reinitialize agents, infer people or economic attributes from buildings or population datasets, or treat spatial IDs as economic or financial IDs. It does not make location affect access, travel, employment, markets, or prices; those require separately specified economic mechanisms and evidence.

M5 does not change M0–M4 architecture, economic assumptions, Ledger behavior, transaction atomicity, ownership, household accounting, physical constraints, event ordering, or deterministic run semantics. Geography remains separate from economic entities and the Ledger. ML cannot select actions, allocate resources, execute transactions, change balances or journals, alter contracts or feasibility, or rewrite historical records. Do not add adaptive behavior to every agent or parameter. Do not introduce a library or model family before the chosen task demonstrates a need.

## Implementation increments within M5

These increments are work steps within M5, not new top-level milestones.

### M5.1 — Associate existing entities with spatial references

Use `SpatialData.associate_initialized_entity_locations(initialized_entity_ids, references)` with UUIDs taken from initialized individuals and/or households. Validate the complete batch against those IDs and the loaded ward, building, and road-node data before storing any references. Preserve existing UUIDs and relationships; keep associations in the runtime geography registry. No random assignment or inference from footprints is allowed.

**Implemented contract:** duplicate entity references, unknown entity UUIDs, unknown ward IDs, buildings not assigned to the referenced ward, invalid road nodes, and conflicting repeat assignments fail before the batch is registered. Repeating the same references is idempotent. Building references remain optional and require an explicit source; M4 footprint data alone does not establish occupancy.

**Deliverable:** completed. See the [M4 geography usage guide](M4_GEOGRAPHY.md) and focused tests in `tests/test_spatial_integration.py`. Final acceptance run: focused spatial tests, 7 passed; full suite, 175 passed.

### M5.2 - Bounded behavioural adaptation

**Status:** Implemented; default disabled by `EconomyConfig.adaptive_behavior_enabled`.

The single adaptive parameter is `Individual.preferred_units_per_month`. At `INFORMATION_UPDATE`, the simulation examines only the prior month's `DemandRecord` for each individual, in UUID order. If desired units exceed affordable units, or the observation has a nonzero demand/financial shock application targeting that individual, the parameter is held. Otherwise, if affordable units exceed fulfilled units, it decreases by one, bounded by the configured minimum. There is no upward adjustment. This runs before `DECISIONS`, with the existing scheduler order unchanged.

An update record stores individual ID, parameter name, observation and update months, old/new values, reason, desired/affordable/fulfilled quantities, observed product price, configured bounds, and rule version. Updates and their audit records are committed together through the existing in-memory event transaction boundary. No Ledger transaction is created.

**Limitations:** no individual price field is added to `DemandRecord`; dynamic-price runs use the prior product `PriceObservation`, while fixed-price runs use configured product price. Shock exclusion relies on committed `ShockApplicationRecord` targets and nonzero magnitude. A fully fulfilled record causes no update because it does not establish latent demand. Audit records exist only for applied changes; inspected-but-held observations remain available only in the current demand/shock state and are later replaced as before.

**Verification:** `tests/test_m52_adaptation.py`: 9 passed. Full suite: 184 passed.

### M5.3 - Evaluate whether ML is needed

**Decision: NO-GO. Defer ML for the current M5 pilot.**

The only plausible narrow task would be predicting an individual's next-month affordable unmet demand and proposing whether to lower `preferred_units_per_month`. The current M5.2 rule already uses the immediately preceding individual demand record to make this bounded decision directly, with no fitted model.

The available training/evaluation data are insufficient for a defensible improvement: `EconomyState.demand` retains only the latest month, the 12-month run is synthetic, and only actual parameter changes receive adaptation audit records. Monthly metrics do not retain individual desired, affordable, and fulfilled histories. There is no independent observed target for preference changes or satisfaction. Pooling agents would not create independent examples because they share the same product market and supply conditions.

A model could be compared on held-out next-month unmet-demand prediction, but the current records do not provide a reliable, persistent labeled history or enough independent runs to assess generalization. A model trained on the same simulation-generated rule would mainly reproduce that rule. It would add fitting, validation, versioning, and failure modes without a demonstrated gain.

Keep the deterministic M5.2 rule as the only adaptation mechanism. It remains default-off, bounded, and parameter-only. Reconsider ML only if a future experiment establishes a distinct prediction target, preserves adequate per-individual longitudinal data across independent seeds, and demonstrates out-of-sample improvement over the deterministic rule. Any later ML output must remain a bounded parameter proposal; it may not select actions or affect resource allocation or financial records.

**Deliverable:** complete; ML deferred. No model or ML dependency is introduced.

### M5.4 — Compare, audit, and close the increment

Run paired adaptive and non-adaptive configurations with matched initial state and seeds. The comparison helper changes only `adaptive_behavior_enabled`, captures each month's existing demand records and `MonthlyMetrics`, and retains the M5.2 parameter-update audit entries. It asserts identical initialized state, Ledger accounts/opening journals, and RNG state, and requires both monthly close reconciliations to pass.

**Result:** the evaluated 12-month synthetic scenario triggered 15 parameter updates and changed later desired, affordable, and unmet demand; fulfilled units remained capped by configured supply. Control and adaptive runs had identical final employment, consumption, production, sales, and profit in this scenario. Repeated matched comparisons reproduced identical report objects.

**Deliverable:** complete. See [M5 comparative evaluation](M5_EVALUATION.md) for configuration, monthly results, and limitations. This is a synthetic verification exercise, not empirical validation or a welfare claim.

## Expected M5 deliverables

- This plan and a concise record of any parameter-specific decisions made before implementation.
- Implemented interface from existing economic entity IDs to separate M4 spatial references; references remain in-memory and do not affect economic decisions.
- One narrowly scoped adaptive parameter contract, if a suitable candidate is established.
- Deterministic baseline and adaptive-off comparison mode.
- Bounded, traceable parameter updates with reproducibility metadata.
- A measured ML justification decision; a small ML pilot only if it provides a justified capability beyond the deterministic baseline.
- Tests and a paired-run report covering behavior, reproducibility, domain boundaries, and existing M0–M4 invariants.

## Acceptance criteria

M5 is complete when all of the following are satisfied:

1. The original M0–M7 roadmap names and sequence remain unchanged, and M5 work is recorded under M5.
2. Spatial references can be associated only with valid existing entity and M4 spatial IDs; unknown IDs fail clearly. Geography remains independently represented and no GIS reference enters a financial account, journal, or Ledger record.
3. Any enabled adaptive parameter has a documented definition, rationale, units, provenance, authorized target scope, valid bounds, maximum adjustment, and update timing. Unselected parameters and agents receive no implicit updates.
4. Parameter changes are indirect: the agent’s existing decision mechanism consumes the changed parameter and independently forms its next decision. No adaptation component chooses or replaces an action.
5. Each applied change records the entity, parameter, previous and new value, time/stage, reason or evidence, rule/model version, bounds, and relevant run configuration. Repeated runs with identical initial conditions, inputs, configuration, and seeds reproduce the same changes and outcomes.
6. Matched adaptive and non-adaptive runs are available. The comparison reports the selected behavior and relevant downstream effects, and distinguishes those effects from the parameter update itself.
7. The deterministic baseline is evaluated first. If ML is integrated, the record shows why the defined task needs it, what it improves over the baseline, and how its proposals remain within M1 governance. If it is not justified, the documented no-go result is accepted and no ML dependency is introduced for the pilot.
8. Verification confirms M0–M4 economic, accounting, event-ordering, reproducibility, and geography/Ledger separation contracts remain satisfied. No empirical calibration or forecast validity is claimed without supporting observations.

No universal numerical performance threshold, parameter bound, or model architecture is prescribed here. Such values must be grounded in the selected parameter, evidence, and experiment design before implementation.

## Milestone closure

M5 is complete. M5.3 is closed as NO-GO, with ML deferred. The next top-level milestone is M6 - Experimentation. M5.1 spatial references remain in-memory metadata and do not create occupancy or location-driven economic behavior.
