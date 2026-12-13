# Adaptive-agent methodology — extraction notes

Authority: `docs/M5_PLAN.md`, `docs/M5_EVALUATION.md`; implementation: `src/urbansim/economy/simulation.py`, `src/urbansim/economy/model.py`, `src/urbansim/economy/experiments.py`. This is **deterministic rule-based parameter adaptation**, not integrated machine learning.

## Mechanism

The sole pilot parameter is each `Individual.preferred_units_per_month`, bounded by `EconomyConfig.preference_units_min` and `preference_units_max`. It is consumed by the ordinary demand decision path. Adaptation defaults off (`adaptive_behavior_enabled=False`). When enabled, `_stage_information` calls `_adapt_preferred_units` before `DECISIONS` (`src/urbansim/economy/simulation.py`).

The rule reads the **previous** month's `DemandRecord` in sorted individual UUID order. It holds the parameter if the record is absent or from another month, a nonzero previous-month demand/financial shock targeted that individual, desired units exceeded affordable units, or affordable units were fully fulfilled. For eligible observed affordable-but-unfulfilled demand, it reduces preference by **one unit**, no lower than configured minimum; no upward update is implemented. With dynamic prices, an absent prior price observation also causes a hold. This is a response to a specific observed shortage, not a general welfare-optimizing algorithm (`src/urbansim/economy/simulation.py`, `_adapt_preferred_units`; `docs/M5_PLAN.md`).

An applied `BehaviourParameterUpdateRecord` includes entity ID, parameter, observation/update month, old/new values, reason, demand quantities, observed price, bounds and rule version. The updated individual records and audit list are prepared/committed through the existing in-memory event boundary, with **no** Ledger posting. No audit record is created for inspected-but-held observations. The revised parameter affects later individual decisions; adaptation does not directly choose purchases or allocate units (`src/urbansim/economy/model.py`; `src/urbansim/economy/simulation.py`).

## Comparison and ML decision

`run_adaptation_comparison` builds matched control/adaptive simulations differing only in the enable flag, checks identical initial state, Ledger opening journals and RNG states, then compares each of 12 monthly closes and demand/update records (`src/urbansim/economy/experiments.py`). The recorded M5 evaluation uses one synthetic eight-person, two-firm seed-2026 case and 15 downward updates; later desired/affordable/unmet demand changes, while supply-capped fulfilled units do not. It does not establish welfare improvement or generalization (`docs/M5_EVALUATION.md`).

M5.3 explicitly decided **NO-GO** on fitting ML: the current state retains only the latest individual demand, the 12-month data are synthetic, changes alone receive persistent audit entries, and there is no independent satisfaction/target label or adequate independent longitudinal sample. A fitted model would add complexity without demonstrated out-of-sample gain over the direct rule. No ML model, library or inference stage is part of this pilot (`docs/M5_PLAN.md`). `README.md` uses aspirational wording about integrated ML; do not repeat it as current implementation.

Verification pointers: `tests/test_m52_adaptation.py`, `tests/test_m54_comparative_evaluation.py`, `tests/test_spatial_integration.py`. Stage 2 inspected code and records; it did not rerun tests.
