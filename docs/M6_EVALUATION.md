# M6 comparative evaluation

**Status: Complete.** This is the final default-scale evaluation. The generated report and manifest under `data/processed/m6/default_scale_five_seed/` are authoritative for detailed per-seed results and ranges.

## Configuration and method

The matrix contains four experiments, five matched seeds (2026–2030), 20 scenario–seed pairs, and 12 months per arm. The configured default was 100 individuals, 10 firms, and 5 positions per firm. Other configuration values, including initial cash, production capacity, fixed price, and treatment settings, are in the manifest. M5 adaptation was disabled. Demand, supply, and financial-availability shocks ran in months 4–6; the fiscal comparison used 0 versus 500 basis points of wage tax with other government settings zero.

Pairs were checkpointed on completion. In the resumed invocation, 12 pairs were executed and eight were recovered from existing valid checkpoints. Those eight were not rerun.

## Observed intervention-minus-baseline differences

Means are descriptive across the five paired seeds; ranges are per-seed minima and maxima from the generated report and manifest.

| Experiment | Outcome | Mean difference | Per-seed range |
|---|---|---:|---:|
| Demand increase | Desired demand | **+180.6 units** | +168 to +198 |
| Demand increase | Affordable unmet demand | +28.6 units | 0 to +132 |
| Demand increase | Firm sales | +71 units | +28 to +93 |
| Production constraint | Production | **−529.8 units** | −549 to −491 |
| Production constraint | Firm sales | −148 units | −216 to −105 |
| Production constraint | Affordable unmet demand | +320.2 units | +232 to +503 |
| Financial-availability stress | Affordable demand | **−8.8 units** | −19 to −1 |
| Financial-availability stress | Affordable unmet demand | −4 units | −20 to 0 |
| Financial-availability stress | Individual consumption | −120,000 paise | −425,000 to +25,000 |
| Wage-tax sensitivity | Assessed tax | **+4,846,000 paise** | +4,390,000 to +5,020,000 |
| Wage-tax sensitivity | Collected tax | +4,846,000 paise | +4,390,000 to +5,020,000 |
| Wage-tax sensitivity | Individual net saving | −4,846,000 paise | −5,020,000 to −4,390,000 |

## Integrity and reproducibility

- 480 monthly arm records; all passed Ledger and inventory reconciliation.
- Zero failed events and zero rejected events.
- 6,480 monthly paired-difference records, with no duplicate aggregate keys.
- 400 per-seed metric records, with no duplicate aggregate keys.
- The manifest records all 20 scenario–seed configurations, matched initialization, seeds, settings, and metric semantics.
- Full test suite: **192 passed in 108.11 seconds** (reported validation result).

## Interpretation limits

Configuration values and treatment magnitudes are synthetic assumptions. Results are not empirical Bengaluru estimates, welfare measurements, or policy recommendations. Five seeds support descriptive comparison, not inferential or causal claims. A lower affordable-unmet count during availability stress can mean fewer units remain affordable; it does not show improved access.

## Artifacts

The original outputs under `data/processed/m6/default_scale_five_seed/` include four scenario CSVs, monthly and per-seed paired-difference CSVs, descriptive summary, manifest, report, and 20 checkpoint pairs. The distribution includes the entire folder with per-file SHA-256 hashes. Use a separate output directory for new experiments. [Reproducibility and rerun instructions](REPRODUCIBILITY.md)

<!-- Superseded compact-scale evaluation follows as source history. The final result above is authoritative.

## Configuration and method

Each comparison ran for 12 months using five matched seeds: **2026–2030**. The shared compact `EconomyConfig` used 12 individuals, 2 firms, 2 positions per firm, household size 3, production capacity 2 units per firm per month, initial individual cash of 250,000 paise, and the default fixed product price of 25,000 paise. Other economy settings retained their defaults. M5 adaptation was disabled.

The demand treatment applied a +2,500 bp demand shock in months 4–6; the production treatment applied a −5000 bp supply shock in months 4–6; and the financial-availability treatment applied a −8000 bp shock in months 4–6. For the fiscal pair, both arms used `GovernmentConfig`; the only difference was wage tax of 0 versus 500 bp. The shock comparisons used the same no-shock baseline per seed; the tax comparison used its own zero-tax baseline so both fiscal arms had the same initialized M3 state.

The runner checked initial state, opening Ledger accounts and transactions, and RNG states before comparing arms. It captured individual demand after each month, kept the existing `MonthlyMetrics`, and checked Ledger and inventory reconciliation at every close. The four CSVs contain 480 arm-month rows, including the no-shock baseline repeated across the three shock comparisons; these correspond to 360 unique simulated arm-month closes. Every close passed, with zero failed or rejected events.

## Observed results

Values below are intervention-minus-baseline differences across seeds. Means are descriptive; ranges show the smallest and largest of five paired seed differences.

| Experiment | Observed result over 12 months |
|---|---|
| Demand increase | Desired demand: mean **+22.8 units** (range 18 to 30). Affordable unmet demand: **+22.2** (17 to 30). Fulfilled units and firm sales did not change. The fixed price remained unchanged. |
| Production constraint | Production and sales each fell by **6 units** in every seed. Affordable unmet demand rose by mean **13.6 units** (9 to 18). |
| Financial-availability stress | Desired and fulfilled units did not change. Affordable demand and affordable-unmet demand each fell by mean **33.8 units** (−73 to −21); individual consumption did not change. The lower unmet-affordable count is a result of fewer units remaining affordable, not improved access. The shock did not change Ledger balances directly. |
| Wage-tax sensitivity | Assessed and collected tax each rose by mean **348,000 paise** (230,000 to 460,000); median **350,000 paise**. Individual net saving fell by the same mean amount. Employment and consumption did not change. |

These outcomes are actual model outputs. The M6 plan's expected responses were hypotheses; this evaluation does not establish welfare effects or real-world policy impacts.

## Artifacts and tests

Generated CSVs, the full settings/seed manifest, and an automatically generated Markdown summary are in [`data/processed/m6/`](../data/processed/m6/):

- `demand_increase_monthly.csv`
- `production_constraint_monthly.csv`
- `financial_availability_monthly.csv`
- `wage_tax_sensitivity_monthly.csv`
- `m6_monthly_paired_differences.csv`
- `m6_per_seed_paired_differences.csv`
- `m6_descriptive_summary.csv`
- `m6_manifest.json`
- `m6_report.md`

Focused M6.1 tests: **2 passed**. Full project suite: **188 passed in 103.97 seconds** using the repository's Python 3.13 virtual environment.

## Limits

The five-seed sample is exploratory. The scenario uses a deliberately small population and low production capacity; initial cash is configured to exercise the financial-availability mechanism. The model has one staple-goods market and fixed prices in these comparisons. These results do not calibrate Bengaluru behavior, test dynamic-price sensitivity, or support causal, welfare, or policy conclusions. Financial-availability shocks alter the affordability calculation, not cash balances or financial records. M6 remains in progress for further experiments.

## M6.2 default-scale validation

The requested default-scale configuration is 100 individuals and 10 firms (5 positions per firm), retaining the 12-month horizon and seeds 2026-2030. A preflight called the existing runner for all four experiments with seed 2026. It had not completed after more than five minutes, so it was interrupted before any results were written. A prior full five-seed default-scale attempt was also interrupted after more than eight minutes without producing results. The runner writes artifacts after the complete batch, so neither attempt yielded partial CSVs or comparable default-scale observations.

A further run of the existing five-seed batch was attempted in the correct `D:\UrbanSim` workspace. It remained active for several minutes without completing and was stopped before producing output files. The repository `.venv` references an inaccessible Python 3.13 executable under `C:\Users\User\...`; the available system Python was 3.14, outside the declared project range (`>=3.13,<3.14`), so this attempt is an additional runtime check, not supported-environment validation.

No default-scale response direction, per-seed difference, variation, reproducibility, or reconciliation result is available from those interrupted batches. The M6.1 compact-scale responses therefore cannot be confirmed or rejected at default scale. The default-scale question remains open; no scenario is identified as ineffective, since the interventions' binding status was not measured.

**Recommended adjustment:** profile a single default-scale 12-month arm, then persist output after each scenario/seed pair and continue the existing five-seed design in separate runs if runtime allows. This changes experiment execution and output timing only. Do not treat the compact-scale results or the interrupted attempts as default-scale validation.

Before that run, provide an accessible Python 3.13 interpreter and recreate or repair the workspace virtual environment. The Python 3.14 attempt is not a substitute for the project's supported runtime.

No code changed for this assessment, so tests were not rerun. The last implementation test result remains 188 passed; this does not validate the uncompleted default-scale runs.
-->
