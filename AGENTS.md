
# UrbanSim — Development Instructions

## 1. Project Context

UrbanSim is an adaptive, geospatial, agent-based urban economic
simulation platform.

- Geographic case study: Bengaluru, India.
- Economic model: Semi-open urban economy.
- Agents: Households, businesses, financial institutions,
  government and external-sector representations.
- Target scale: 10,000+ computational agents.
- Primary language: Python 3.13.

The platform combines:
- Agent-based economic simulation.
- Geospatial modelling.
- Statistical analysis and machine learning.
- Bounded adaptive agent behaviour.
- Scenario experimentation and visualisation.

## 2. Learning-First Development

The developer wants to understand the entire implementation.

Therefore:

1. Explain concepts before implementing them.
2. Explain mathematical and economic assumptions.
3. Explain software architecture and design decisions.
4. Explain unfamiliar Python syntax and programming concepts.
5. Prefer educational explanations over unexplained code generation.
6. Never assume the developer understands a library merely
   because it is being used.

## 3. Implementation Rules

- Prefer readable, modular and maintainable Python.
- Avoid unnecessary abstractions and premature optimisation.
- Do not introduce dependencies without explaining why.
- Keep simulation, economic logic, geography and analytics
  conceptually separate.
- Avoid unrelated modifications.
- Do not silently change established economic assumptions.
- Ask before implementing major architectural changes.


## 4. Economic Model and ML-Driven Adaptation

### Agent Behaviour
- Agents make decisions through explicit behavioural rules,
  mathematical models and documented probabilistic mechanisms.
- Agent behaviour must remain interpretable and traceable.

### Machine Learning Integration
- Machine learning is a core component of UrbanSim,
  not merely an external analytics or reporting tool.
- ML models must be capable of directly influencing
  selected behavioural parameters of individual agents.
- Parameter adaptation must be agent-specific rather
  than restricted to aggregate population-level adjustments.
- ML models may use observed agent states, historical
  behaviour, economic conditions and simulation outcomes
  to determine parameter adjustments.
- The resulting adjustments must feed back into the
  simulation and influence subsequent agent decisions.

### Adaptive Behaviour
- Parameter updates must be bounded by defined constraints.
- Adaptation mechanisms must be documented, interpretable
  and reproducible.
- The simulation must record parameter changes and
  their effects on agent behaviour.
- ML must influence parameters, not arbitrarily override
  the agent decision-making process.
- Preserve the ability to compare adaptive and
  non-adaptive simulation runs.

### Architectural Separation
Maintain distinct but interconnected components:
1. Simulation engine — executes agent behaviour.
2. ML/analytics engine — learns patterns and produces
   agent-specific parameter adjustments.
3. Adaptation mechanism — applies those adjustments
   to individual agent states.
4. Agent decision mechanisms — use the updated parameters
   when determining subsequent actions.

Do not reduce ML integration to dashboards, predictions
or recommendations alone.


## 5. Testing and Reproducibility

- Write tests for new functionality.
- Use pytest for automated testing.
- Use controlled random seeds where stochastic behaviour
  is involved.
- Identical configurations and seeds should produce
  reproducible results.
- Validate economic accounting and simulation invariants.
- Explain what each test verifies.

## 6. Working Procedure

Before modifying files:

1. Inspect the relevant existing code.
2. Explain the problem and proposed solution.
3. Identify relevant concepts and assumptions.
4. Describe which files will change.
5. Wait for approval when the change is substantial.

After implementation:

1. Explain every changed file.
2. Explain important functions and classes.
3. Run relevant tests.
4. Report test results and limitations.
5. Suggest the next logical learning step.

## 7. Scope Control

- Do not implement the entire platform at once.
- Follow the project's development milestones.
- Do not implement GIS, machine learning or dashboards
  before their foundations are established.
- Do not invent economic rules to fill unspecified gaps.
- Clearly distinguish prototypes from validated models.

## 8. Communication

Treat the developer as a student and engineering collaborator.

The goal is not merely to produce working software.
The goal is to help the developer become capable of
understanding, maintaining and independently reproducing it.

## M1 Specification Authority

Before implementing, modifying, or extending any part of UrbanSim, read `docs/M1_SPECIFICATION.md` in full.

Treat that document as the authoritative source for the model's architecture, economic rules, mathematical contracts, agent behaviour, simulation dynamics, and implementation constraints.

If an implementation request conflicts with the specification:
- Do not silently choose one interpretation.
- Identify the conflict and explain its implications.
- Ask for clarification before changing the model's established rules.

## Core Invariants

- All posted financial transactions must use immutable, balanced double-entry journal entries.
- Posted transactions must be atomic. Never allow partially posted transactions.
- Account balances must be derived from journal entries.
- Internal monetary accounting uses integer paise. Do not store fractional paise in posted entries.
- Preserve explicit ownership, liabilities, household contributions, and shared-expense arrangements. Household membership does not imply pooled ownership or income.
- Individuals remain autonomous decision-makers. Households are associated entities, not automatic decision-making substitutes.
- The scheduler determines when agents act, not what they decide.
- Simulation execution must be deterministic when given identical initial conditions, parameters, and random seeds.
- Preserve consistent event ordering and accounting snapshots.

## Machine Learning Governance

Machine learning may analyse governed information and recommend or apply bounded changes to explicitly authorised model parameters.

ML influence must remain indirect and parameter-only:
- ML may influence subsequent agent behaviour through authorised parameters.
- ML must not directly select agent actions or override agent decisions.
- ML must not directly allocate resources, execute transactions, or modify financial ledgers.
- ML must not bypass physical constraints, contracts, accounting rules, or historical records.
- All parameter changes must respect defined bounds and be traceable.

## Implementation Discipline

- Implement incrementally according to the M2 implementation plan in the M1 specification.
- Prefer clear, modular Python implementations over premature optimisation.
- Write tests for mathematical rules, accounting invariants, and state transitions.
- Run relevant tests after each meaningful change.
- Do not silently change established model assumptions to make tests pass.
- Document new assumptions and unresolved decisions.
- Do not mark a stage complete until its acceptance criteria are satisfied.

## Project Scope

UrbanSim is an adaptive geospatial agent-based economic simulation and intelligence platform.

The initial implementation should prioritise a correct, deterministic economic simulation core. Do not prematurely introduce complex infrastructure, machine learning systems, or large-scale geospatial processing before the underlying model is validated.

## Autonomous Engineering and Decision-Making

Codex is authorised to independently handle routine engineering decisions and minor implementation details.

### Proceed autonomously
- Fix minor bugs and test failures.
- Improve test coverage and test quality.
- Refactor small sections without changing behaviour.
- Clean up imports, naming, formatting, and duplication.
- Add validation and error handling consistent with existing contracts.
- Resolve straightforward implementation ambiguities using existing project conventions.

### Pause for approval
- Changes to M1 specifications or economic assumptions.
- Changes to global invariants or domain boundaries.
- Changes to financial accounting, transaction atomicity, or ledger semantics.
- Architectural decisions with significant downstream consequences.
- Changes that weaken determinism, reproducibility, auditability, or data integrity.

### Implementation discipline
- Prefer completing a coherent increment over stopping for every minor issue.
- Run relevant tests after changes and the full suite before reporting completion.
- Distinguish confirmed defects from potential risks.
- Report assumptions and unresolved limitations.
- Never claim validation without actually running tests.
- Do not commit unless explicitly authorised.

When a minor issue is discovered during a larger task, fix it if it is within scope rather than asking for permission.

## Implementation, Review, and Correction Protocol

For each implementation task:

1. Implement the requested behavior with the smallest reasonable solution, reusing existing project infrastructure.
2. Review the complete diff before declaring the task complete. Check for unnecessary abstractions or indirection, speculative future-proofing, duplicated functionality, M1/invariant violations, missing tests, and relevant edge cases.
3. Simplify the implementation where this preserves correctness. Fix ordinary defects autonomously and repeat the review.
4. Run focused tests, then the full suite when appropriate. Never claim tests passed unless they were run.
5. Report unresolved issues and consequential decisions explicitly.

UrbanSim is a CS mini-project, not a production simulation framework. Prioritise a small, reliable, demonstrable urban economy, the twelve-month run, straightforward configurable domain rules, existing infrastructure, and minimal dependencies. Avoid speculative infrastructure, unnecessary patterns, premature optimisation, and scope beyond the documented requirements. Preserve double-entry accounting, atomic monetary events, deterministic scheduling, agent autonomy, and reproducibility.

Resolve ordinary implementation details autonomously. Request clarification before consequential changes to economic assumptions, accounting semantics, core invariants, transaction guarantees, scheduler lifecycle semantics, or significant architecture. Do not invent milestones or change the documented roadmap.

At completion, report what was implemented; tests and results; review findings and corrections; complexity removed; remaining limitations or decisions needing approval; and Git status. Do not commit or push without explicit authorization.
