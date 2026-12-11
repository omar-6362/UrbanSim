# M5 comparative evaluation

**Status:** M5.4 complete. This is a synthetic simulation comparison, not empirical validation.

## Configuration

Both arms used seed **2026** and the same 12-month `EconomyConfig`: 8 individuals, 2 firms, 2 positions per firm, household size 4, and production capacity 2 units per firm per month. Other settings retained their defaults, including fixed price of 25,000 paise per unit. Optional banking, government, external trade, and shock configurations were not enabled.

The control set `adaptive_behavior_enabled=False`; the adaptive arm set it to `True`. The comparison confirmed identical initialized economy state, Ledger accounts and opening journals, and RNG states. No other configuration field differed.

## Measures and results

Demand values below are sums of the existing individual `DemandRecord` fields captured after each monthly close. Unmet affordable demand is `affordable_units - fulfilled_units`. Updates count the existing M5.2 audit records for that month.

| Month | Control desired / affordable / fulfilled / unmet | Adaptive desired / affordable / fulfilled / unmet | Adaptive updates |
|---:|---:|---:|---:|
| 1 | 23 / 23 / 4 / 19 | 23 / 23 / 4 / 19 | 0 |
| 2 | 23 / 23 / 4 / 19 | 15 / 15 / 4 / 11 | 8 |
| 3 | 23 / 23 / 4 / 19 | 11 / 11 / 4 / 7 | 4 |
| 4 | 23 / 23 / 4 / 19 | 9 / 9 / 4 / 5 | 2 |
| 5-12 (each month) | 23 / 23 / 4 / 19 | 8 / 8 / 4 / 4 | 1 in month 5; 0 thereafter |

There were **15** one-unit downward parameter updates, all traceable to individual IDs, prior-period observations, and the existing M5.2 audit records. The adaptive and control demand trajectories diverged from month 2. Fulfilled sales stayed at 4 units monthly in both arms because configured supply constrained sales.

In month 12, both arms had 2 employed and 6 unemployed individuals, 100,000 paise total individual consumption, 4 units of firm output and sales, and -300,000 paise summed firm profit. Ledger and inventory reconciliations passed at every monthly close in both arms.

Repeated control and adaptive runs with the same seed produced identical comparison reports. Focused tests: 2 passed. Full suite: 186 passed.

## Interpretation and limits

The configured shortage scenario exercised M5.2 and reduced desired and unmet demand. It did not increase realized sales or change the reported final employment, consumption, production, sales, or profit measures. These observations do not establish welfare improvement or predictive validity.

This is one small synthetic scenario and one seed, with a deliberately low production capacity to trigger the rule. It does not estimate behavior under empirical Bengaluru conditions, report multi-seed uncertainty, or establish how adaptation performs under other prices, shocks, or supply regimes. M5.3 remains NO-GO; no ML model or dependency was used.

## Closure

M5.1 spatial association, M5.2 bounded deterministic adaptation, the M5.3 ML NO-GO decision, and M5.4 paired comparative evaluation are complete. M5 is ready to close and M6 is next.
