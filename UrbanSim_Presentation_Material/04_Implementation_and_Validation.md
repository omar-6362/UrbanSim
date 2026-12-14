# Implementation and validation

## Evidence for the defence

| Evidence | Configuration and result |
|---|---|
| M5 bounded adaptation | Seed 2026, 8 people, 2 firms, 2 positions/firm, 2 units of firm capacity and 12 months per arm. Fifteen one-unit parameter updates occurred. From month 5, adaptive desired demand was 8 units versus 23 in control. Both fulfilled 4 units per month. |
| M6 matched synthetic experiments | Four scenarios, five seeds (2026–2030), 100 people, 10 firms, 5 positions/firm and 12 months per arm. The archive contains 20 completed pairs and 480 arm-month records. Every recorded close reconciled, with zero failed and rejected events. |
| M6 selected results | Demand shock: desired demand +180.6 units (168 to 198). Production constraint: output −529.8 units (−549 to −491). Financial availability: affordable demand −8.8 units (−19 to −1). Wage-tax comparison: assessed tax +4,846,000 paise (4,390,000 to 5,020,000). Figures are intervention minus control over 12 months, averaged over five matched seeds. |
| M4 fixed geography | Eight provisional wards, 1,906 OSM roads, 349 OSM land-use polygons and 26,615 Google Open Buildings footprints in the offline pilot. Extrusion heights are schematic. |
| v1.2 host baseline | 238 pytest passes, zero failures and two native-only skips. Native groups passed 16/16, 12/12 and 5/5, including both WebEngine cases. Offline smoke rendered all four layers and reconciled two months. A native M5 run displayed twelve matched months and stopped its worker in 0.522 s. Fifty-six hashes and twenty archived checkpoints passed. |
| v1.2.1 verification | See the [v1.2.1 change record](../docs/v1.2/V1_2_1_CHANGE_RECORD.md) for results independently observed after the UI changes. |

[M5 evaluation](../docs/M5_EVALUATION.md) · [M6 evaluation](../docs/M6_EVALUATION.md) · [v1.2 closeout](../docs/v1.2/V1_2_CLOSEOUT.md) · [Capability audit](../docs/v1.2/CAPABILITY_INTEGRATION_MATRIX.md)

## Presenting results

Use the [verified chart and figures](Diagrams_and_Visuals/ASSET_INDEX.md) for effect sizes and the native captures for desktop evidence. The older compact demo chart remains a separate synthetic example. The measured target-scale run used 10,000 individuals and completed 3 of 12 months. Report the outstanding clean Windows installation and COM diagnosis separately. Reconciliation checks internal accounting and inventory. The simulation results cannot establish empirical effects on Bengaluru or causal policy impacts.
