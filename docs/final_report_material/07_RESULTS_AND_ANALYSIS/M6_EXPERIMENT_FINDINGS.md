# Original M6 experiment findings — evidence extraction

The **original** output under `data/processed/m6/default_scale_five_seed/` is the authority; `docs/M6_EVALUATION.md` and `m6_report.md` explain it. Four controlled synthetic scenario pairs used 100 people, 10 firms, five positions/firm, 12 months/arm, matched seeds **2026–2030**, fixed prices and adaptation off (`m6_manifest.json`). Differences below are **intervention minus baseline** over each 12-month pair, then descriptive means/ranges across five seeds. They are not Bengaluru estimates or policy/welfare effects.

| Experiment / measure | Mean difference | Per-seed range | Interpretation |
|---|---:|---:|---|
| Demand increase, desired units | **+180.6 units** | +168 to +198 | Configured +2,500 bp demand shock raised desired quantities during months 4–6. |
| Demand increase, affordable unmet | +28.6 units | 0 to +132 | Shortage response varied by seed; an average masks zero lower bound. |
| Demand increase, firm sales | +71 units | +28 to +93 | Model sales rose, constrained by supply/affordability. |
| Production constraint, domestic output | **−529.8 units** | −549 to −491 | Configured −5,000 bp supply shock reduced production. |
| Production constraint, sales | −148 units | −216 to −105 | Lower output constrained realized sales. |
| Production constraint, affordable unmet | +320.2 units | +232 to +503 | Unfulfilled affordable demand increased. |
| Financial-availability stress, affordable units | **−8.8 units** | −19 to −1 | Configured −8,000 bp availability shock reduced spendable capacity. |
| Financial-availability stress, affordable unmet | −4 units | −20 to 0 | Fewer units remained affordable; this is **not** improved access. |
| Financial-availability stress, individual consumption | −120,000 paise | −425,000 to +25,000 | Seed-level variation includes a positive endpoint; do not impose a universal sign. |
| Wage-tax sensitivity, assessed tax | **+4,846,000 paise** | +4,390,000 to +5,020,000 | 0 versus 500 bp wage tax, other government settings zero. |
| Wage-tax sensitivity, collected tax | +4,846,000 paise | +4,390,000 to +5,020,000 | Collected amount equalled assessment in these model runs. |
| Wage-tax sensitivity, individual net saving | −4,846,000 paise | −5,020,000 to −4,390,000 | Model cash-flow counterpart under this configuration. |

Sources for every row: `data/processed/m6/default_scale_five_seed/m6_report.md`, `m6_per_seed_paired_differences.csv`, and `docs/M6_EVALUATION.md`. Stage 3 **independently recomputed four bold key rows** from the original per-seed CSV with decimal arithmetic: five rows per metric; means/ranges exactly matched **180.6 [168,198]**, **−529.8 [−549,−491]**, **−8.8 [−19,−1]**, **4,846,000 [4,390,000,5,020,000]**. The remaining eight rows were transcribed/cross-checked against the original generated report, not independently recalculated here.

Stage 3 also counted **400** per-seed metric rows and **6,480** monthly paired-difference rows; the four scenario monthly CSVs contain **120 rows each = 480 arm-month records**. All 480 rows have `ledger_reconciled=True`, `inventory_reconciled=True`, `failed_events=0`, `rejected_events=0` in the stored CSVs. The checkpoint folder has 20 CSV and 20 JSON files. The three shock comparisons reuse a no-shock baseline per seed, so 480 rows are output rows, not 480 independent simulated closes. The final recorded invocation newly executed 12 pairs and recovered eight valid checkpoints; those eight were not rerun (`docs/M6_EVALUATION.md`).

`tests/test_m61_experimental_runner.py` tests byte-identical repeated output and interrupted/resumed aggregate reconstruction on **compact** test configurations. It does **not** establish an independent byte-identical rerun of the original 100/10 five-seed archive. The M6 runner's built-in `M6_BASELINE_CONFIG` is 12 people/two firms for compact verification; the original manifest's `base_economy_config` records the separate 100/10 default-scale run. No new M6 run or output modification occurred in Stage 3.
