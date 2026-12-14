# Performance evidence — separated conditions

These are historical recorded measurements from `docs/V1.1_INCREMENT_3.md`, `docs/V1.1_INCREMENT_5.md`, `docs/V1.1_INCREMENT_6.md` and `docs/M7.5_DESKTOP_GUIDE.md`. Stage 3 ran **no** benchmark. Different processes, map settings, host loads and phases must not be combined into a speedup claim.

## Initialization, native Windows engine/worker

`docs/V1.1_INCREMENT_3.md`: 500 firms, 20 positions/firm, 24 configured months, seed 2026, standard government-disabled configuration. Timer excludes Python import and Qt/GIS startup. One run per row; seconds rounded to milliseconds.

| Individuals | Individuals | Households | Firms/vacancies | Opening Ledger | Scheduler/state snapshots | Total initialization |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0.002 s | 0.001 s | 0.047 s | 0.005 s | 0.275 s | **0.331 s** |
| 1,000 | 0.021 s | 0.010 s | 0.050 s | 0.013 s | 0.608 s | **0.702 s** |
| 5,000 | 0.164 s | 0.047 s | 0.047 s | 0.054 s | 0.800 s | **1.112 s** |
| 10,000 | 0.353 s | 0.094 s | 0.046 s | 0.112 s | 2.931 s | **3.536 s** |

The old 1,000-person cProfile constructor took **16.8 s**, with **13.0 s** in repeated Ledger invariant checks. Old uninstrumented initialization was **0.558 s** at 100 and **3.185 s** at 1,000; the pre-change 10,000-person constructor was not timed to completion. After optimizing the M3 validator, the optional 114,514-account target foundation took **5.77 s**, versus **204.61 s** at an intermediate code state. These figures do not give one clean common-environment speedup ratio for all scales. Separate engine-only process working set: **139 MiB peak sampled** at the standard 10,000 target with government disabled; a government-enabled run in that process took **10.72 s** and reached about **240 MiB peak sampled**. These exclude Qt WebEngine.

## First completed month, engine only

`docs/V1.1_INCREMENT_6.md`: Windows, 500 firms × 20 positions, seed 2026, government off; initialization excluded. The documented table is from the first optimization pass; host load varied.

| Individuals | Interactions | Settlement | Invariants | Metrics | Complete first engine month |
|---:|---:|---:|---:|---:|---:|
| 100 | 0.505 s | 0.225 s | 0.044 s | 0.059 s | **1.191 s** |
| 1,000 | 0.602 s | 2.345 s | 0.263 s | 0.398 s | **4.388 s** |
| 5,000 | 15.360 s | 48.367 s | 1.256 s | 1.197 s | **74.305 s** |
| 10,000 | 15.284 s | 108.929 s | 3.369 s | 3.950 s | **139.013 s** |

All four month closes reconciled Ledger/inventory. Settlement dominates at 5,000 and 10,000. The original target run was still in Interactions at 138.6 s, so no completed same-scale pre-change month time exists. A **separate final-code** comparison at 1,000 people and 500 firms measured **6.91 s government off** and **20.11 s government on**, both reconciled. It is under different host load and must not replace the 4.388 s row or predict government-on target runtime.

An exact small-output comparison at 100 people/10 firms matched state, ordered journals and metrics hashes across two months with government on/off and repeated seeds. Its earlier baseline timings were **66.75 s** (off) and **79.92 s** (on); final timings **0.17–0.31 s** and **0.44–0.63 s**, respectively (`docs/V1.1_INCREMENT_6.md`). This validates a small-case optimization output comparison, not target-scale speedup.

## GUI publication, responsiveness and duration

`docs/V1.1_INCREMENT_5.md` bounded target probe (10,000 people, 500 firms, 20 positions, 24 configured months, seed 2026): Information Update at **1.26 s**, Decisions **6.77 s**, Submission **12.16 s**, Validation **18.09 s**; cancelled at Validation. This demonstrates checkpoint responsiveness, **not** a complete month. In another native close probe the simulation thread finished about five seconds after Close and GIS preparation completed around ten seconds, with feedback; atomic posting/state copies/GIS calls remain noninterruptible until they return.

`docs/V1.1_INCREMENT_6.md` native target GUI run: 10,000 people, 500 firms × 20 positions, seed 2026, **12 configured months**, optional map disabled for isolation. First published/rendered snapshot observed at **230.2 s** and second at **485.8 s cumulative** from Start. Both month closes reconciled, and rows displayed 10,000 people and 500 firms. About **10.5 s** elapsed from second snapshot publication to rendered-row observation under shared host load; it is a GUI delivery/rendering observation, not engine month time. A **sampled peak process working set of 325 MiB during month two** is not a full-run peak or minimum RAM requirement. App closed normally after month two. The other ten months were not run/verified in this target test.

`docs/M7.5_DESKTOP_GUIDE.md` separately records **full default-scale** 100-person/10-firm/5-position/12-month GUI runs of **9 min 17 sec** and **13 min 17 sec** on the existing host; the latter occurred during concurrent build/tests. These are complete default-horizon runs, not the 10,000-person target, and are not directly comparable with isolated engine-month timings above.

No documented target-scale 24-month duration, complete 12-month target GUI duration, hardware-normalized scaling law or full-run memory peak exists. Avoid extrapolation.


## Later map-enabled target evidence

The v1.2 native probe used seed 2026, 10,000 individuals, 2,500 households, 500 firms and 20 positions per firm, with the map active and optional economic modules off. It initialized in 1.089 s and published three reconciled closes out of twelve. The three publication intervals were 64.783, 98.209 and 94.334 s. Cooperative cancellation preserved those closes at 300.115 s from Start. The largest observed GUI heartbeat gap was 743 ms. These timings include publication effects, have no measured peak memory, and do not establish a full-horizon time or a speedup against the map-disabled v1.1 run. v1.2.1 did not repeat this target workload. [Target-scale record](../../v1.2/V1_2_CLOSEOUT.md)
