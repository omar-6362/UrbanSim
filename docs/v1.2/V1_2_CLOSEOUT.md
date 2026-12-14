# UrbanSim v1.2 closeout

**Complete Functional Integration · Phase 5 · 14 December 2026**

**Conditionally ready, with clearly documented outstanding acceptance criteria.** The development-host evidence supports a demonstration of the integrated desktop, model and experiments. Full target-scale execution, independent Windows installation and diagnosis of the intermittent Windows native-test warning remain open.

## Scope and operating workflows

| Workspace | Supported workflow and boundary |
|---|---|
| Configuration and timeline | Review Basic and Advanced settings, initialize, verify the effective configuration, then run, pause, step or cancel. Restart requires a fresh initialization. Published results and terminal status remain distinguishable. Scenario controls use the existing typed pricing, trade, shock and adaptation settings. |
| Agents and households, Market, Government and Finance | Filter full IDs, inspect latest-close links and records, and review monthly metrics. Finance distinguishes cash and deposits, principal and interest, accrual and payment, and assessment and collection. Supported loan, recovery and fiscal operations are gated by worker state and model rules. Manual fiscal actions are limited to setup. |
| Overview and Infrastructure | Use the offline ward, road, land-use and building layers, theme controls, feature search/selection, ward-assigned footprint pages and point-based nearest-node lookup. Flat buildings are the default and extrusion height is schematic. |
| Experiments | Open the original M6 archive, run a matched control/adaptive M5 comparison, or run supported M6 scenarios and seeds into a separate user directory. Cancel at safe boundaries and resume validated completed M6 pairs. |
| File exports and Help diagnostics | Export accepted settings before the first close, published history/selected close, scoped inspection and experiment results. Review environment, rendering, source integrity and export-directory diagnostics separately. |

The native PySide6 window owns controls and selection. A simulation worker owns the engine and supplies immutable published results and scoped details. The experiment worker publishes separate results. The GIS worker prepares source data and serves bounded lookups through the existing MapLibre/WebChannel desktop integration. Reports record source scope, version, timestamp and run identity where applicable. The history CSV/JSON compatibility tests still pass. Existing exports and experiment checkpoints have no live-engine restoration path.

No Phase 5 change touches economic rules, month processing order or scheduler semantics. The regression covers integer paise and normalization, immutable balanced double-entry journals, Ledger-derived balances, atomic posting and reversal, deposits, loan accrual and repayment, arrears and recovery, Treasury and fiscal flows, trade settlement units, tax collection and the nominal/real distinction. Scheduler tests cover deterministic ordering, failed events, frozen snapshots, RNG checkpoint/rollback and documented process-local event atomicity. Individual autonomy and explicit ownership and contribution boundaries remain in force.

## Geographic scope and data integrity

The M4 study-area data have provisional boundaries and limited coverage. Spatial queries use longitude/latitude input and EPSG:32643 planar distance for nearby road nodes. A footprint page contains assigned source records. Neither footprint counts nor building extrusions provide measured height, occupancy, density or travel cost. The validated entity-reference interface has no supplied production assignment dataset. The application therefore has no basis for plotting production agent locations. OSM and Google Open Buildings attribution and the M4 source-provenance and redistribution notes remain in the existing data documentation. Synthetic economic outputs do not represent empirical observations about Bengaluru.

`python Scripts/verify_project_data.py` passed for the **seven original M4 files and 49 original M6 files** in `data/distribution-v1.json`. All **20** original M6 scenario/seed pairs separately passed the existing runner's checkpoint validator against their expected settings. Verification read the archives without regenerating them.

## Regression and reproducibility

| Check | Phase 5 result |
|---|---|
| Full pytest collection on Windows with Qt offscreen | **234 passed, 0 failed, 2 skipped** in 109.49 s. Native WebEngine cases were the two skips. |
| Native Qt map, phase 4 and exports selection | **12 passed** in 50.71 s, including the two WebEngine cases, both themes, camera and schematic building mode, search/selection, GIS lookup, diagnostics and export compatibility. |
| Native Qt phase 2 and 3 selection | **12 passed** in 9.24 s in a separate process. Covers typed controls, inspection, diagnostics, finance and scenario paths, experiment cancellation/resume, compact M6 UI completion and shutdown during an experiment. |
| Seeded engine replay | The six-month cross-domain fixture ran seed 2026 twice. Final state, monthly metrics, ordered journal, event history and close snapshot state and metadata compared exactly. Seed 2027 produced a different final state and still reconciled. A separate initialization test verified differences in synthetic population characteristics. |
| Default desktop settings versus direct engine | The Phase 2 test compares exact metrics and ordered journal entries from desktop defaults with an equivalent direct run. The assertion uses a single close. |
| M5 desktop worker versus direct runner | Matched inputs, exact checked demand values, and exact committed update records, including a run with actual updates. A separate native UI check clicked Run for 8 individuals, 2 firms and 2 positions per firm, seed 2026. All 12 months appeared in the overview table with matched arms, and the worker cleaned up in 0.497 s from Start to observed completion. |
| M6 desktop worker versus direct runner | Compact production-constraint comparison, seeds 2026 and 2027, 12 months per arm. Cancellation after the first completed pair excludes the incomplete second pair from checkpoint publication and prevents a final aggregate manifest. Resume reuses the first pair and produces byte-identical official output files to uninterrupted direct execution. Animation, rendering, environment logs and report timestamps are outside those exact comparisons. |

## Windows diagnostic and deployment boundaries

Both targeted native pytest processes emitted `0x8001010d` and completed all selected tests. Windows `certutil -error` identifies this HRESULT as `RPC_E_CANTCALLOUT_ININPUTSYNCCALL`, an outgoing COM call attempted during input-synchronous dispatch. A stack showed the GUI opening the window with GIS preparation active on its worker. The second process also emitted it without a Python frame, and Phase 4 saw it in an experiment-view test without an active map. The captured evidence identifies the kind of COM failure but does not establish the responsible component, a root cause or a causal link to the earlier broader native suite stall. The diagnostic remains visible.

The standalone `python -m urbansim_app --verify-offline <new-report.json>` exited successfully without that diagnostic in its output. All four layers rendered, with 8 wards, 1,906 roads, 349 land-use polygons and 26,615 footprints. The bridge reported Ward 1 selection, zero intercepted requests blocked, four saved scenarios and two reconciled closes for the 12-individual smoke simulation. Initial map render was about 923 ms and the building render metric was about 2,324 ms. These are same-host smoke timings.

The tests ran with the existing Windows 11 project environment and Python 3.13.17. PySide6 imported as 6.12.1 with working WebEngine and WebChannel modules. The project uses component distributions, so the PySide6 umbrella package's absent metadata is expected here. GeoPandas 1.2.1 and Pyogrio 0.13.0 imported. No separate clean Windows guest was available. A clean installation still needs to follow [the reproducibility instructions](../REPRODUCIBILITY.md) and run the standalone offline smoke using installed dependencies and original inputs. The request counter covers the application's monitored WebEngine path. Host-wide network isolation is a separate unverified condition.

## Target-scale run and performance

Repeat the native probe from the project environment with `python Scripts/probe_v12_desktop.py --run-budget 300`. It uses the default seed 2026 and baseline economic settings, with 10,000 individuals, 2,500 households, 500 firms and 10,000 positions at 20 per firm. Government, configured lending, trade, shocks, dynamic pricing and adaptation are disabled in this profile. The map renders and confirms WebChannel readiness before initialization. The run uses Start with a 12-month configured horizon. The five-minute execution budget bounds development-host resource use while recording completed close publications. The same host ran other acceptance checks during part of the measurement. Peak memory was not instrumented.

| Phase 5 measurement | Observed time |
|---|---:|
| Initialization request to Ready | 1.089 s |
| Start to publication of month 1 | 64.783 s |
| Month 1 to month 2 publication | 98.209 s |
| Month 2 to month 3 publication | 94.334 s |
| Start to month 3 publication | 257.325 s |
| Start to confirmed cancellation | 300.115 s |
| Maximum gap of the 50 ms GUI timer | 0.743 s across 4,864 heartbeats |

**Three of 12 months completed.** Every published close confirmed the expected population, households and firms, Ledger and inventory reconciliation, and zero failed and rejected events. The current month at cancellation was excluded from published results. The probe confirmed Cancelled, retained exactly three closes and exited after its workers stopped. Initialization and execution timings exclude map startup. Monthly durations include publication and GUI polling lag. The timer confirms continuing event-loop delivery and measures the longest observed delay. These measurements support partial target-scale acceptance.

Earlier measurements remain separate. Phase 4 recorded one published target-scale Step in 89.262 s with a 411 ms maximum GUI timer gap. Its 10,000-row microbenchmark measured 48.90 ms for the former eager formatting path and 0.81 ms for the lazy model reset, excluding painting and simulation work. Phase 3 recorded a native compact M6 pair in 3.090 s with a 94 ms maximum observed heartbeat gap. Neither measurement establishes a full target-horizon runtime.

## Capability counts and acceptance disposition

The Phase 5 [integration matrix](CAPABILITY_INTEGRATION_MATRIX.md) recorded **32 areas, 8 adequate, 19 partial and 5 inaccessible in the desktop**. Of the five, B11 interbank and central-bank policy, B23 trained ML and B28 durable live restore lack usable backend implementations. B20 validated geographic associations and B21 production agent locations depend on valid authorized assignments. Production placement also needs agreed placement semantics. No capability grade changed during Phase 5 acceptance.

Configured reports and supported operating workflows passed their documented regression checks. Remaining acceptance work is independent fresh-Windows installation, full 12-month target-scale execution, and reproducing and isolating the Windows COM diagnostic. Configuration import and presets, generic desktop retry, deeper historical finance and relationships, post-close fiscal actions and empirical calibration remain deferred. These would require, respectively, a validated input schema, defined safe recovery boundaries, an explicit retention policy, economic and lifecycle review, or suitable observations and calibration methodology. No model or architecture decision was required to complete this acceptance pass.

Phase 5 changed the native verification probe and the three v1.2 closeout, matrix and plan documents. The probe adds budgeted Start, per-close integrity and timing checks, and graceful cancellation verification. The existing regression suite needed no relaxation or repair. The acceptance pass identified no reproducible application defect that justified changing product code.

## Supplementary integration and acceptance

The subsequent [capability completion record](FINAL_CAPABILITY_COMPLETION.md) documents a second source audit and additional desktop integration. It brings the count to **16 adequate, 11 partial and five inaccessible**. The Phase 5 suite counts, timing measurements and 3-of-12 target run above are historical results from before the supplementary changes.

The supplementary full suite passed **238 tests, with 0 failures and 2 native-only skips**, in 94.44 s. Both WebEngine cases passed in the native selection, and the standalone offline smoke passed. The supplement revalidated all 56 original data hashes and 20 M6 checkpoints. The target-horizon, clean-Windows and COM-diagnostic acceptance limits remain open.

The [v1.2.1 change record](V1_2_1_CHANGE_RECORD.md) separately records published-history navigation, shared typography and refreshed academic presentation material. The v1.2.1 full suite finished with 240 passes, zero failures and two offscreen-only skips. Both skipped cases passed natively. The results above remain the v1.2 baseline.
