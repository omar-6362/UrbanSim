# Capability to desktop interface matrix

This matrix records the v1.2 baseline. v1.3 adds opt-in synthetic ward totals in historical dashboard and JSON views, plus an optional ward-anchor constraint on labour eligibility. The offline geographic layers still represent fixed M4 source data. See the [v1.3 implementation and configuration record](../V1_3_GEOSPATIAL_INTELLIGENCE.md).

See [backend inventory](BACKEND_CAPABILITY_INVENTORY.md) for status and tests. Columns **C / O / V / I** mean configurable, operational, observable and inspectable. **Y** means supported, **P** means limited, **—** means absent or inapplicable. An automatic engine stage can be operational without a dedicated button. A status message about a missing capability does not count as access. **Adequate** means meaningful current coverage, **Partial** means a useful integration exists with a remaining gap, and **Inaccessible** means no usable desktop path for that capability. Dedicated diagnostic, archive and execution rows intentionally represent different workflows.

| ID | Capability | C/O/V/I | Grade | Existing screen and data path | Decision / gap |
|---|---|---|---|---|---|
| B01 | Entities | Y/Y/Y/P | Partial | Full-UUID detail at safe boundaries, including synthetic traits and retained relationships. | Some historical attributes and linked detail are absent from the retained projection. |
| B02 | Household accounts | Y/Y/Y/P | Partial | Latest detail shows members, expense shares and contributions. Retained closes show memberships, contributions and linked events. | No complete individual history of shared expenses or historical Ledger balances. |
| B03 | Employment and wages | Y/Y/Y/P | Partial | Configure synthetic skill/productivity draws and matching weights. Inspect employer, wage and linked wage events from retained closes. | Monthly snapshots omit historical vacancy links and application/matching traces. |
| B04 | Production/inventory | Y/Y/Y/P | Partial | Firm recipe, capacity, product and stock details. Retained closes include stock and linked production/sale events. | No complete inventory movement ledger. |
| B05 | Demand/market | Y/Y/Y/Y | Adequate | Configuration sets demand bounds independently of adaptation. Market shows desired, affordable and fulfilled quantities. Entity detail uses retained demand records. | One synthetic good. |
| B06 | Dynamic price | Y/Y/Y/Y | Adequate | Validated dynamic settings, selected-month nominal and real price, and recorded supply used by the next update. | Fixed price is the default. No intermediate calculation trace is retained. |
| B07 | Shocks | Y/Y/Y/Y | Adequate | Validated schedules and selected-month application records, with paging through affected UUIDs. | Financial shocks change affordability through the existing model. |
| B08 | Ledger/settlement | —/Y/Y/P | Partial | Finance includes opening references, posted journals by account, owners, boundary balances and reversal links. | No close-time Ledger balance history. Raw posting/reversal bypasses domain coordination. |
| B09 | Bank/deposits | Y/Y/Y/P | Partial | Bank position with supported safeguards. Deposits search by record or depositor UUID and show the paired Ledger accounts/balances. | Current balances only. |
| B10 | Firm credit | Y/Y/Y/Y | Adequate | Confirmed origination and recovery, exact schedules and rounding, loan events and relevant journals. Published closes expose retained principal, accruals and arrears. | Configured firms and safe operation boundaries. |
| B11 | Interbank/policy | —/—/—/— | Inaccessible | No underlying implementation | Outside v1.2. |
| B12 | Wage tax | Y/Y/Y/Y | Adequate | Configured rate, published totals, per-person current or closed liabilities, and fiscal event/journal lookup. | Wage tax only. |
| B13 | Fiscal spending/debt | Y/P/Y/Y | Partial | Configured budgets and servicing, setup commands, fiscal event/journal lookup and frozen monthly actuals/holdings. | Manual fiscal commands are setup-only. Individual-funded setup debt remains gated. |
| B14 | Setup/initialization | Y/Y/Y/Y | Adequate | Basic/Advanced settings include synthetic traits, matching weights, demand bounds and the existing optional modules. Effective values and cross-reference validation remain in the existing worker path. | Accepted settings are reportable. Configuration file import has no established round-trip contract. |
| B15 | Scheduler/effects | —/Y/P/— | Partial | Timeline exposes execution phase and elapsed time | Explain stage and safe-boundary status; inspect meaningful outcomes via B29. Keep queue internal. |
| B16 | Run lifecycle | Y/Y/Y/Y | Adequate | Timeline runs, pauses, resumes, steps, cancels and resets; completed-month selection | Preserve semantics; clarify overloaded Cancel/Reset and busy states. |
| B17 | External trade | Y/Y/Y/Y | Adequate | Monthly totals plus event lookup with dated FX quotes, conversion and rounding, settlement change and paged firm allocations. | One configured foreign currency. Settlement position is separate from domestic Ledger cash. |
| B18 | Map features | Y/Y/Y/Y | Adequate | Overview and Infrastructure; local map layer controls, source-backed search/selection and indicators | Preserve current offline stack and schematic height labeling. |
| B19 | Spatial/index queries | Y/Y/Y/Y | Adequate | Infrastructure exposes containing ward, ward-assigned footprint pages and nearby graph nodes with projected coordinates, source wards and undirected degree. | Bounded read-only results. Planar proximity does not describe routes or travel time. |
| B20 | Spatial references | —/—/—/— | Inaccessible | No run-scoped spatial association handoff | Integrate explicit validated references only when legitimate assignments exist. |
| B21 | Production locations | —/—/—/— | Inaccessible | Map explains the absence of coordinates. | Conditional on authorized source positions. The current workflow has no placement pipeline. |
| B22 | Adaptation | Y/Y/Y/Y | Adequate | Default-off bounds, selected-month committed updates and bounded person lookup from the worker. | Existing downward rule and eligibility guards apply. |
| B23 | Trained ML | —/—/—/— | Inaccessible | No underlying runtime | Keep deferred. |
| B24 | Adaptation comparison | Y/Y/Y/Y | Adequate | Dedicated M5 result source launches matched controls and displays monthly outcomes and update records. | One seed per comparison. |
| B25 | M6 comparisons | Y/Y/Y/Y | Adequate | Original archive opens first. The worker accepts any subset of official scenarios and distinct seeds, with progress and result provenance. | Fixed supported scenarios and twelve months per arm. Partial runs show status and completed-pair coverage. |
| B26 | Pair checkpoint resume | Y/Y/Y/Y | Adequate | Resume verifies the user directory descriptor and completed checkpoint settings, coverage and digests. | Resumes completed pairs only. |
| B27 | Reproducibility | Y/Y/Y/Y | Adequate | Accepted settings can be exported before the first close. Simulation, inspection and experiment reports carry scope and run provenance. Seeded baseline and checkpoint replay tests remain in place. | Reports and pair checkpoints do not restore a live engine. |
| B28 | Live run restore | —/—/—/— | Inaccessible | No backend service | Outside v1.2. |
| B29 | Validation and failures | —/Y/Y/P | Partial | Reconciliation, failed/rejected counts, failure stage and capped event details with available journal IDs and retry eligibility | Exact stage attribution is available for worker failures. Desktop retry remains deferred. |
| B30 | Domain records | —/—/Y/P | Partial | Bounded lookup of current and retained entity/finance records, including event and journal links. | Lookups depend on the retained projection and active worker. No complete audit replay or durable state access. |
| B31 | Snapshots and exports | P/Y/Y/P | Partial | Existing exports retain their schemas, with additive market and M5 data. Scoped finance reports distinguish published month and current boundary. | Availability ends at retained records. Reports cannot serialize or restore the engine. |
| B32 | Offline/archive diagnostics | —/Y/Y/Y | Adequate | Help checks interpreter, package metadata, map preparation/rendering, original M4/M6 file hashes and export directory writes. Native smoke command covers local page and bridge, saved comparisons and two reconciled months. | Windows exception diagnostic remains unresolved. Ordinary checks and the smoke command do not certify host-wide offline isolation. |

**Supplementary totals:** 32 rows, **16 adequate**, **11 partial**, **5 inaccessible**. The eight upgrades are B05, B06, B07, B10, B12, B14, B17 and B25. The inaccessible rows are B11, B20, B21, B23 and B28. See the [final capability completion record](FINAL_CAPABILITY_COMPLETION.md) for the evidence and residual limits.

Phase 4 entry audit traced each row to the current constructor/worker, dashboard, finance and experiment controls, map bridge, and export paths. Phase 3 test evidence and residual limits are in [its implementation record](PHASE_3_IMPLEMENTATION.md). B11, B23 and B28 lack a usable implementation. B20 has a reference API but needs authorized assignments. B21 has no production placement pipeline or supplied positions.

See the [Phase 4 implementation record](PHASE_4_IMPLEMENTATION.md) for the evidence behind the three changed grades, the complete audit disposition and current test limits.

## Historical Phase 5 acceptance audit

All 32 areas retain their Phase 4 grades. The five inaccessible desktop paths have two distinct reasons. **B11, B23 and B28** are outside v1.2 because no usable backend implements interbank or central-bank policy, trained ML or durable live-engine restore. **B20 and B21** are conditional on authorized assignments and valid location data. B20 has a validated reference API. B21 also needs an agreed placement workflow for any production use.

| Areas | Acceptance evidence and limits |
|---|---|
| B01–B05, B30 | Seeded direct-engine results, verified Qt entity projections and UUID selection, and latest-close inspection and report tests. Historical relationships, detailed demand and stock-movement coverage remain limited. |
| B06–B10, B12–B14, B17 | M3 cross-domain replay, domain accounting and desktop tests cover settings, price and shock effects, banking and fiscal actions, tax, trade and bounded journal reads. Command gates and historical inspection limits still apply. |
| B15–B16, B29 | Scheduler failure, rollback and ordered close tests, desktop worker lifecycle and diagnostics, and native target-scale close publication and cancellation. No desktop retry or scheduler queue editing. |
| B18–B21 | Native layer, theme, camera, extrusion and feature selection tests exercise M4. Spatial queries use bounded source-backed lookups. No production agent positions are available. |
| B22, B24–B26 | Bounded adaptation records and exact M5 worker/direct values. A compact M6 run verifies cancellation and byte-identical resumed/direct results. All 20 original checkpoint pairs pass archive validation. |
| B27–B28, B31 | Exact seeded replay, accepted settings, scoped report and provenance tests, and compatibility tests. Reports and resumable M6 pairs have different contracts from a restorable live engine. |
| B32 | Manifest SHA-256, diagnostics and native standalone offline smoke. The clean-guest check and the cause of Windows diagnostic `0x8001010d` remain open. |

See the [v1.2 closeout](V1_2_CLOSEOUT.md) for tested configurations, run horizons and release acceptance limits.

For current B20–B21 status, see the [v1.3 desktop spatial integration record](../V1_3_GEOSPATIAL_INTELLIGENCE.md). The desktop now supports synthetic ward membership, ward aggregates and filtered inspection of published closes. Point-level agent locations remain unavailable. The grades above record v1.2 acceptance.
