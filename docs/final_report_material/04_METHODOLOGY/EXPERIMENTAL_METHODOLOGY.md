# M6 experimental methodology — extraction notes

Design and code: `docs/M6_PLAN.md`, `src/urbansim/economy/experiments.py`; original archived conditions: `data/processed/m6/default_scale_five_seed/m6_manifest.json`; interpretation boundaries: `docs/M6_EVALUATION.md`. Detailed numerical effects belong in the later results extraction.

## Paired design

Four one-factor-at-a-time comparisons use the same synthetic `EconomyConfig` baseline: **100 individuals, 10 firms, five positions per firm and 12 months**, with M5 adaptation disabled. Five matched seeds 2026–2030 give 20 scenario–seed pairs. Each pair has a baseline and intervention arm; the runner checks initialized state, account/opening journals and RNG state match before interpreting differences. Shared shock controls may be reused within a seed. This is an internally controlled simulation comparison, not a calibrated Bengaluru policy evaluation (`src/urbansim/economy/experiments.py`, `run_m6_experiments`, `_run_experiment_arm`; `docs/M6_PLAN.md`).

| Scenario | Sole configured change | Timing |
|---|---|---|
| Demand increase | No shock versus +2,500 basis-point demand shock | Months 4–6 |
| Production constraint | No shock versus −5,000 basis-point supply shock | Months 4–6 |
| Financial-availability stress | No shock versus −8,000 basis-point availability shock | Months 4–6 |
| Wage-tax sensitivity | Government wage-tax rate 0 versus 500 basis points; other government settings zero | Configured fiscal comparison |

Treatment magnitudes and fixed prices are synthetic inputs. The shock channels alter specified demand, production or spendable-resource calculations; a shock application itself is not a monetary posting (`src/urbansim/economy/simulation.py`, `src/urbansim/economy/model.py`).

## Execution, integrity and outputs

Each arm runs 12 `MinimalEconomySimulation.run_month()` calls. The runner records demand totals, monthly metrics, failed/rejected events and Ledger/inventory reconciliation, rejecting a non-reconciled close. After each pair, a checkpoint CSV and JSON sidecar are written; the sidecar records config/settings and a CSV hash. With `resume=True`, `_valid_pair_checkpoint` checks identity, seed, configuration, 24 baseline/intervention rows, integrity flags and checksum before reuse. Final aggregate CSVs, manifest and Markdown report are built from pair rows (`src/urbansim/economy/experiments.py`). The original archived matrix contains 49 files: four scenario CSVs, aggregate summaries/manifest/report and 20 CSV+JSON checkpoint pairs (`data/distribution-v1.json`).

The resumed final invocation executed 12 pairs and recovered eight previously valid pairs; it did not rerun those eight (`docs/M6_EVALUATION.md`). Monthly and per-seed differences are intervention minus baseline, summarized descriptively across five seeds. Neither five seeds nor the configured scenarios support statistical causal inference, real-world welfare effects or empirical Bengaluru estimates. Lower affordable-unmet demand during a financial stress can mean affordability fell; do not label it improved access. Stage 2 did not run new experiments or recalculate aggregate effects.
