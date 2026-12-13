# M6 plan — Experimentation

**Status: Complete and closed.** The four-experiment default-scale matrix, checkpoint recovery, reconciliation checks, generated summaries, and full test suite have met the M6 closure criteria.

## Scope

M6 added a controlled paired-scenario runner using existing economy, shock, fiscal, metrics, scheduler, and Ledger behavior. It introduces no new economic response rule, policy instrument, spatial effect, or ML model. M5 adaptation was disabled. The experiment results are synthetic outputs, not empirical Bengaluru estimates, welfare measurements, or policy recommendations.

## Configured experimental assumptions

The completed matrix contains four experiments and five matched seeds (2026–2030), for 20 scenario–seed pairs and 12 months per arm. The shared `EconomyConfig` used 100 individuals, 10 firms, and 5 positions per firm; the other settings are recorded in the generated manifest. The model uses a single staple-goods market, fixed prices for these comparisons, and synthetic initial conditions. Treatment values are controlled inputs, not empirical estimates or recommendations.

| Experiment | Configured comparison |
|---|---|
| Demand increase | No shock vs +2,500 bp demand shock in months 4–6 |
| Production constraint | No shock vs −5,000 bp supply shock in months 4–6 |
| Financial-availability stress | No shock vs −8,000 bp availability shock in months 4–6 |
| Wage-tax sensitivity | 0 bp vs 500 bp wage-tax rate; other government settings zero |

The runner persists each completed pair as a checkpoint, then builds aggregate CSV, JSON manifest, and Markdown report outputs. In the resumed invocation, 12 pairs were executed and eight were recovered from existing valid checkpoints. This is checkpoint-based resumption; recovered pairs were not rerun.

## Verification and observed results

The generated report and manifest are the detailed result authorities. Their observed mean intervention-minus-baseline differences include:

- Demand increase: **+180.6 desired units** (per-seed range 168 to 198).
- Production constraint: **−529.8 production units** (range −549 to −491).
- Financial-availability stress: **−8.8 affordable units** (range −19 to −1).
- Wage-tax sensitivity: **+4,846,000 paise assessed tax** (range 4,390,000 to 5,020,000).

The final aggregate has 480 arm-month records; every record passed Ledger and inventory reconciliation, with zero failed or rejected events. The monthly paired-difference file has 6,480 records and no duplicate aggregate keys. The per-seed metric file has 400 records. The full test suite result recorded for this run is **192 passed in 108.11 seconds**.

See [M6 evaluation](M6_EVALUATION.md) for the per-seed descriptive ranges and interpretation. The original outputs and checkpoints under `data/processed/m6/default_scale_five_seed/` are part of the reproducible distribution. [Data setup and verification](REPRODUCIBILITY.md)

## Interpretation limits

These are synthetic model outputs under configured assumptions. They are not empirical Bengaluru estimates, welfare measurements, or policy recommendations. Five matched seeds provide descriptive exploratory comparisons only. The observed differences do not establish causal effects or real-world validity. In particular, lower affordable-unmet demand under availability stress can reflect fewer units remaining affordable; it is not evidence of improved access. No M6 scenario is a calibrated policy experiment.

## M6 closure criteria

- Four planned comparisons completed at the configured 100-person, 10-firm, five-position scale.
- Five matched seeds and 12 months per arm recorded in the manifest.
- All 480 monthly Ledger and inventory close checks passed; failed and rejected event counts were zero.
- Aggregate paired-difference records and keys reconciled to the expected matrix.
- Generated report, manifest, documentation, and full-suite result agree.

All criteria are met. M6 is formally closed; M7 is the next milestone. See [roadmap](ROADMAP.md).
