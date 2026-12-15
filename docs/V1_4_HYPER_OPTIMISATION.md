# UrbanSim v1.4 performance reconnaissance

The starting checkout was clean on master at `3cb3a6a1531b56bce3949218e1ea5ec76731693c`. The local v1.3.1 tag, live GitHub tag target and live master all pointed to that commit. Historical target-scale acceptance remains open.

## Baseline

The Windows host reported an Intel Family 6 Model 186 processor with 12 logical CPUs and 64-bit CPython 3.13.17. The headless economics probe included construction and two closes, with seed 2026, eight positions per firm and one firm per 20 people. The three-run wall-clock medians at 100, 400 and 1,000 people were 0.2175 s, 0.8169 s and 2.5228 s. The respective ranges were 0.2166–0.2229 s, 0.8143–0.9110 s and 2.0538–2.5744 s. Host timings varied between sessions.

At 400 people the instrumented run took 2.198 s cumulative. Snapshot capture accounted for 1.230 s across 22 snapshots, including 1.225 s in recursive freezing and 0.467 s in the economy projection. Deep copying accounted for 0.330 s, including 0.253 s in the economy-specific copy routine. These cumulative timings overlap. The existing projector already interns repeated immutable UUID and date strings. The freezer still rewalked flat immutable rows and rebuilt their tuples.

Repeated full M4 geography loads took 3.757 s, 3.245 s and 3.246 s on the same host. These are process-local repeated loads, with no attempt to clear OS caches. The desktop already uses a derived display cache. Its historical timeline sends a selected ward summary through the existing WebChannel, separate from source geography loading. No new renderer latency measurement was taken.

## Decision 1 — Reuse flat immutable snapshot rows

The scheduler returns an existing exact tuple when each element has an exact immutable built-in type. Other tuples still take the recursive path, including tuples with mutable children or custom values. This preserves the snapshot schema, ordering and values. It also avoids allocating replacement row tuples while preserving the existing string interning. The settlement transaction path is unchanged.

The comparison alternated the baseline and new freezer in the same interpreter, with four wall-clock samples per variant. Both shared the same simulation configuration. Peak and retained Python allocation measurements used a separate traced 400-person run for each variant.

To reproduce the workload, instantiate `MinimalEconomySimulation(EconomyConfig(population=n, firm_count=n//20, positions_per_firm=8, months=2, seed=2026))` and call `run_month()` twice. Time construction and both closes together with `perf_counter()`. Compare with v1.3.1 under the same interpreter and alternate execution order. For memory, start tracemalloc before construction and read current and peak bytes after the second close while the simulation is still retained.

| Metric | Before | After | Change |
| --- | ---: | ---: | ---: |
| 100 people, two closes, median | 0.10740 s | 0.10055 s | −6.4% |
| 400 people, two closes, median | 0.84090 s | 0.66770 s | −20.6% |
| 1,000 people, two closes, median | 2.30725 s | 2.27235 s | −1.5% |
| 400 people, traced peak | 9,603,495 B | 9,206,623 B | −4.1% |
| 400 people, traced retained | 9,027,727 B | 8,631,039 B | −4.4% |

Wall-clock ranges overlapped at every scale. At 400 people they were 0.4215–1.1488 s before and 0.4389–0.9253 s after. At 1,000 people the difference between medians was small relative to the spread. These samples establish the measured allocation reduction and suggest a runtime benefit on these workloads. They do not establish a target-scale speedup. Allocation figures report Python allocations tracked by tracemalloc, not total working set.

For seeds 2026 and 2027, the baseline and changed freezer produced equal economic state, per-stage snapshot values, metrics, ordered journal records and RNG states after two closes. Ledger and inventory reconciled. The focused scheduler, Ledger, economic, spatial and sale-replay selection passed 77 tests. This change only touches the scheduler freezer and its tests. Sale failure capture overhead was measured in v1.3.1, and this increment did not remeasure it.

The broader offscreen suite passed 254 tests. Four native-only WebEngine tests skipped under offscreen Qt, and three 10,000-person initialization cases were deliberately deselected to keep this reconnaissance bounded. The selected native Windows test passed, exercising all twelve historical months of a compact 24-person run. The original 56 M4/M6 files matched the SHA-256 manifest. No 10,000-person initialization or simulation ran.

## Investigation order

1. **Settlement copying.** Measure at larger bounded populations and later closes. Separate cloning around each event from domain record creation and validation. Any change must preserve ownership isolation, retry behaviour, ordered journals and the original RNG state.
2. **Snapshot projection and retention.** Profile repeated UUID formatting and cumulative economic-event projections. Measure retained memory across a horizon before proposing further sharing. Compare all snapshot stages against the baseline.
3. **GIS preparation and queries.** Split the existing loader timing into file I/O, CRS, index construction and joins. Measure repeated ward and road queries and compare stable IDs, CRS and result ordering before changing cache or index policy.
4. **Historical rendering and exports.** Measure timeline-to-frame and data serialization independently on native Windows. Check payload size, rendering responsiveness and resource teardown. The historical target map gate remains a separate acceptance check.
5. **Parallelism.** Consider profiling independent GIS or analytical tasks first. Ordered economic transactions remain serial unless a bounded experiment demonstrates identical outputs and a material end-to-end gain after Windows process, serialization and memory costs.

## Decision 2 — Evaluate reuse of the economic-state copy plan

The baseline probe timed the settlement callback registered with the scheduler, summing its elapsed time across three closes per run. It used seed 2026, eight positions per firm and one firm per 20 people. The five baseline samples at 100, 400 and 1,000 people had medians of 0.03794, 0.16710 and 1.41973 s. Ranges were 0.03460–0.03975, 0.16412–0.30069 and 1.32767–1.48485 s, respectively.

At 400 people, cProfile reported 0.808 s of cumulative settlement time, including 0.633 s inside event transactions, 0.357 s in deep copying and 0.073 s discovering dataclass fields on 2,692 copies. These nested figures overlap. Posting and its validation remained substantial but were outside the change.

The candidate reused one immutable field-copy plan for the standard `EconomyState`. Subclasses still discovered their declared fields. Both versions copied the same containers and used the same memo handling and transaction boundaries.

In the baseline-versus-change comparison, both implementations produced equal economic state, ordered journals, balances, settlement outcomes, RNG states and snapshot values for seeds 2026 and 2027 at 400 people. A separate 24-person run injected a sale-post failure. Failed state, pending journals, failure records and retry results matched exactly. The retry posted the sale once and reconciled inventory and Ledger. The regression test checks that nested price-history dictionaries and subclass fields remain private to a copy.

The paired comparison alternated implementation order in one interpreter, using six samples per implementation and population. Each measurement sums the three settlement callbacks for the same workload listed above. Times are seconds.

| Population | Before median (range) | After median (range) |
| ---: | ---: | ---: |
| 100 | 0.06845 (0.03457–0.10449) | 0.06855 (0.03249–0.08968) |
| 400 | 0.34497 (0.28979–0.40797) | 0.28891 (0.27387–0.47667) |
| 1,000 | 1.13056 (1.06172–1.31750) | 1.10768 (1.05504–1.14535) |

The ranges overlap at every population. The comparison does not establish a settlement speedup. One traced 400-person whole-run pair measured 15,282,653 B before and 14,321,387 B after at peak, with 14,687,599 B and 13,726,333 B retained. These are single Python allocation observations and do not establish a repeatable memory reduction.

The isolated copy benchmark used eight alternating samples of 3,000 copies of the same completed 400-person state. The before median was 83.65 ms (75.20–109.59 ms) and the candidate median was 89.54 ms (72.72–99.99 ms). The candidate passed 97 bounded regression tests, but neither timing comparison established a benefit. The experimental code and its copy-isolation test were removed. All 56 original M4/M6 file hashes matched. No target-scale initialization or simulation ran.

The next settlement investigation is to measure how much data each event copies as the history grows, with input isolation and candidate isolation measured separately.

## Decision 3 — Transaction copy growth, snapshot freezing and ledger checks

The baseline retained Decision 1 and used the original economic-state copy method. A six-close headless workload used seed 2026, one firm per 20 people and eight positions per firm. Uninstrumented construction-plus-run samples had medians of 0.8605, 3.8910 and 10.4801 s at 100, 400 and 1,000 people, respectively (three runs each). The ranges were 0.7611–0.8621, 3.3729–5.4144 and 10.1868–10.9665 s.

A separate three-run sample per population timed individual `run_month()` calls with `perf_counter()`, excluding construction. The table reports medians and ranges in seconds for representative closes.

| Population | Close 1 | Close 3 | Close 6 |
| ---: | ---: | ---: | ---: |
| 100 | 0.0378 (0.0368–0.0404) | 0.0738 (0.0665–0.0799) | 0.1193 (0.1138–0.1314) |
| 400 | 0.2983 (0.1492–0.3244) | 0.5035 (0.4110–0.6737) | 0.9006 (0.8790–0.9420) |
| 1,000 | 0.8758 (0.7616–0.8848) | 1.9769 (1.4393–2.1340) | 3.1532 (2.8323–4.0130) |

The separate 400-person cProfile run took 5.631 s. Cumulative hot paths included snapshots (3.451 s, including projection at 1.637 s), settlement (1.342 s), event transactions (1.136 s), deep copying (0.748 s), and ledger invariants (0.427 s). These times overlap. The snapshot projector's economic-event rows accounted for 0.994 s, and the flat-tuple predicate's generator accounted for 0.328 s. Dataclass copy-plan caching was not retried.

The 42 guarded stage callbacks totalled 1.458 s, including settlement. Outside those callbacks, the profile measured 66 snapshots, 0.261 s in monthly metric construction and 0.253 s in the scheduler's economic invariant callback. Sorting accumulated 1.639 s across 1,364 calls and overlaps with snapshot projection. The profile did not isolate another stage-level collection reuse opportunity that justified changing the execution path.

### Copy and memory growth

The following 400-person probe combined tracemalloc with per-copy timers. The event counts are cumulative references to existing event records traversed by each close's copies. The event list is shallow-copied, while other fields follow their existing shallow or recursive policy. These instrumented times are useful for locating cost and should not be compared with uninstrumented wall-clock timings.

| Close | Input / candidate copies | Input / candidate event references | Input / candidate copy time | Retained / peak Python bytes |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 444 / 444 | 77,490 / 77,884 | 61.5 / 58.9 ms | 3,105,824 / 3,602,972 |
| 3 | 626 / 626 | 678,381 / 678,947 | 101.4 / 91.1 ms | 12,029,133 / 12,623,873 |
| 6 | 590 / 590 | 1,688,466 / 1,689,055 | 57.4 / 51.9 ms | 33,801,669 / 34,431,773 |

The scheduler also made ten rollback copies and seven stage-handler input copies per sampled close. Their combined traced time was 3.29, 2.70 and 2.42 ms in closes 1, 3 and 6. Sixteen defensive state reads per sampled close added 3.10, 2.20 and 1.96 ms. Scheduled-event isolation added at most 0.21 ms per sampled close. Transaction input and candidate copies traverse increasingly long event lists even though their measured elapsed times vary. They protect different ownership boundaries. The copy counts and history growth alone do not justify removing either copy. Retained memory includes historical snapshots and accumulated economic records. This probe does not apportion retained bytes between those owners or measure total allocation traffic.

### Local candidates

Ledger reconciliation checks posted accounts directly and again through posted-journal validation. A trial removed the first check for posted journals and retained the pending-account check. Ten paired batches measured medians of 0.56114 s before and 0.56116 s after, with the candidate faster in four pairs. The experiment was removed.

A direct type-set lookup improved the isolated freezer median from 0.29677 s to 0.26857 s across ten paired batches, but can invoke custom metaclass hashing. An identity-based lookup avoided that risk and was faster in four of ten pairs, with median 0.28072 s versus 0.27599 s before. Its three paired 400-person runs also had a higher median (3.4046 s versus 3.1682 s). The original Increment 1 freezer remains active.

Both areas passed baseline/candidate equality for complete economic state, metrics, ordered posted and pending journals, balances, transaction outcomes, failures, RNG and stage snapshots. The injected sale-post failure also produced identical failed state and retry behaviour. The retry posted the affected transaction once, and both Ledger and inventory reconciled.

### Snapshot UUID formatting

The UUID-to-text helper accounted for 0.910 s of cumulative profile time, including 0.428 s of UUID string conversion. A per-projection dictionary was tried first across all UUIDs, then restricted to exact UUIDs in the repeated economic-event entity IDs. Neither trial added persistent state. On one completed 400-person state, the restricted trial produced the same projection and improved eight of eight paired samples of 15 projections (0.56208 s median before, 0.47454 s after). A single traced projection pair measured 2,416,475 B and 1,474,471 B at peak. This single observation is sensitive to warm allocator and interning state and does not establish a repeatable memory reduction.

The restricted trial's six-close, construction-inclusive comparison used four alternating pairs per population in one interpreter. Times are seconds.

| Population | Baseline median (range) | Candidate median (range) |
| ---: | ---: | ---: |
| 100 | 0.4629 (0.4243–0.7558) | 0.4128 (0.4044–0.6501) |
| 400 | 3.3955 (2.9967–3.9798) | 2.9631 (2.8787–3.3996) |
| 1,000 | 10.9500 (9.9789–12.7207) | 11.5793 (10.3015–12.3644) |

The ranges overlap at every scale, and the candidate's median rose at 1,000 people. Neither dictionary variant was added to production. The 400-person profile still identifies snapshot projection and freezing as the largest measured cost. A useful next comparison would isolate cumulative event-history projection at each representative close and attribute retained bytes to immutable snapshot rows versus live history before trying further sharing. There was no change to the scheduler order, copy boundaries, Ledger, or economic rules in Increment 3.

### Verification and scope

The retained working tree matched the original economic projector at seeds 2026 and 2027 across all stages of six closes at 100 people. A 24-person failure-injection probe verified equal failed state and retry results, exactly one posted copy of the affected sale journal and reconciled Ledger and inventory on close. The final bounded suite covered the Ledger, scheduler, economy, event transactions, sale replay, spatial allocation, M3 integration and external trade. It passed 103 tests in 13.65 s, with zero failures or skips. No tests were added or changed in this increment. All 56 original M4/M6 hashes matched `data/distribution-v1.json`. The broader desktop and native suites were outside this headless performance investigation. No 10,000-person initialization or simulation was run.

## Decision 4 — Reuse immutable event conversions between snapshots

Baseline `3cb3a6a` included the unstaged Increment 1 freezer change and its tests. Six-close runs used the Increment 3 configuration: seed 2026, one firm per 20 people and eight positions per firm. A new 400-person cProfile run measured 3.077 s cumulative in snapshot construction, 1.464 s in projection, 0.827 s under the economic-event row generator, 0.784 s under the shared UUID formatting helper, 1.133 s in settlement and 0.643 s under deep copying. These are nested timings. The row generator's exclusive time was 0.165 s and UUID string conversion across all callers was 0.370 s. The combined sorting figure includes generator execution. It cannot be attributed solely to comparisons.

The scheduler takes 11 snapshots per close, each reprojecting its entire current event list. Baseline timings below report seconds for total close and the sum of its 11 projector calls, excluding construction. Entries are medians from three runs. Visits count rows traversed and materialized, including repeated rows. Closing records count the length of the last projected event list.

| People | Close | Total close | Projection | Visits | Closing records |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 1 | 0.0369 | 0.0120 | 430 | 105 |
| 100 | 3 | 0.0649 | 0.0258 | 3,300 | 392 |
| 100 | 6 | 0.1094 | 0.0521 | 8,126 | 832 |
| 400 | 1 | 0.1401 | 0.0471 | 1,616 | 394 |
| 400 | 3 | 0.2550 | 0.0995 | 11,412 | 1,394 |
| 400 | 6 | 0.4468 | 0.2044 | 30,644 | 3,157 |
| 1,000 | 1 | 0.3958 | 0.1198 | 4,116 | 1,004 |
| 1,000 | 3 | 0.7876 | 0.2536 | 28,692 | 3,501 |
| 1,000 | 6 | 1.3500 | 0.5080 | 76,604 | 7,891 |

At 400 people, the independent baseline close ranges were 0.1358–0.1690, 0.2493–0.3643 and 0.4239–0.5165 s. Projection ranges were 0.0447–0.0594, 0.0983–0.1513 and 0.1940–0.2341 s. The workload itself explains why row visits rise: every projection walks the entire current history and formats its identifiers and timestamps even when no event changed. At 400 people, visits increased nearly 19-fold while total projection time increased 4.3-fold because projection also includes other state. These data do not establish an asymptotic sort cost.

The economy snapshot adapter now retains the previous projection's eligible event-to-row entries per simulation. A hit requires the same strongly referenced frozen record. A miss reconstructs the row and retains it only when every projected input uses an exact immutable type and the datetime uses the standard UTC zone. Custom types and dynamic time zones take the original conversion path. The current list is always the source of membership, so replacements sharing an event ID are recomputed, removals disappear, and duplicate records remain duplicate rows. The full tuple sort remains in place, including secondary fields for ties. The dictionary is replaced after each successful event-row projection and is bounded by the size of one history. A failed stage or close can leave derived entries from its last projection until the next call, but those entries can only be reused for records present in the next input. The cache cannot publish a snapshot, post an event or restore state.

This is incremental conversion of eligible rows. Fully differential publication would need to track ordered insertions, replacements and removals across stage rollback, failed closes and retries, while still emitting the existing complete snapshot. The observed gains justify local conversion reuse. A second source of truth for the published history is unnecessary. The uncached projector remains available for full-history comparison.

### Paired measurements

A first three-pair, uninstrumented trial alternated the original projector with a prototype row cache and included initialization and six closes. The rows and scheduler freezer were otherwise unchanged.

| People | Baseline median (range), s | Prototype median (range), s |
| ---: | ---: | ---: |
| 100 | 0.4279 (0.4169–0.4433) | 0.3338 (0.3267–0.3706) |
| 400 | 1.6652 (1.6307–1.7046) | 1.3256 (1.3181–1.4967) |
| 1,000 | 5.3253 (5.2403–5.4047) | 4.2009 (4.0706–4.2571) |

At 400 people, the baseline and prototype both retained 91,661 projected event rows across 66 stage snapshots. The existing freezer rebuilt the same number of outer row tuples in both versions. Distinct nested entity-ID tuples fell from 91,661 to 3,157. The freezer already reuses these flat immutable tuples, so the row cache shares them across historical snapshots without a new freezer path. A separate nested-tuple freezer trial checked whether every frozen child was identical and safely reusable. It preserved exact output but added a second traversal and was slower than the row cache alone at 100 and 400 people. It was kept out of the scheduler.

The second comparison used the actual retained adapter, the original projector from `3cb3a6a` with the working-tree freezer, and the retained adapter plus the experimental recursive freezer. Three runs per mode and population rotated execution order, with a timer around the projector and each close. These timings were collected without tracemalloc. The 1,000-person timings varied considerably and the baseline/candidate ranges overlapped in that batch. The faster uninstrumented prototype and independently measured allocation reductions provide additional evidence, with no target-scale extrapolation.

| People | Baseline six closes + setup, s | Adapter six closes + setup, s | Adapter + recursive freezer median, s | Baseline → adapter projection for closes 1 / 3 / 6, s |
| ---: | ---: | ---: | ---: | --- |
| 100 | 0.4244 (0.4138–0.4545) | 0.3886 (0.3588–0.4735) | 0.4184 | 0.0106→0.0118 / 0.0273→0.0140 / 0.0536→0.0170 |
| 400 | 1.7637 (1.7446–1.9184) | 1.3932 (1.2938–1.4702) | 1.4827 | 0.0603→0.0411 / 0.0996→0.0555 / 0.2214→0.0685 |
| 1,000 | 10.3450 (5.1923–11.5830) | 7.2581 (5.9458–9.5541) | 8.8802 | 0.2417→0.2241 / 0.5737→0.2671 / 0.9753→0.4273 |

At 400 people, close medians changed from 0.1706/0.2581/0.4547 s to 0.1310/0.2212/0.3007 s at closes 1/3/6. At 1,000 people, first-close time rose from 0.7646 to 0.8603 s, while the middle and late close medians fell from 1.7346/2.6047 s to 1.3124/2.3743 s. The remaining costs include traversing and sorting the full event list and recursively freezing each snapshot. These still grow with retained history.

### Memory ownership

Separate traced runs started tracemalloc before constructing each simulation. At each sampled close, the probe first read current and maximum traced bytes, then walked live event records and the published event rows with `getsizeof`, counting each object identity once and assigning common values to live history first. The graph estimates include record shells, tuples and directly visited scalar values. Event-history tuple containers and snapshot index entries were measured separately. This is a logical ownership estimate. Some objects predate tracing, shared scalars have several owners, and Python allocator arenas and process RSS are outside these measurements.

| 400-person close | Live event graph, MB | Indexed event containers, MB | Published event rows before → after, MB | Traced retained before → after, MB | Traced peak before → after, MB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.196 | 0.014 | 0.341 → 0.266 | 4.648 → 4.602 | 5.146 → 5.100 |
| 3 | 0.602 | 0.157 | 3.264 → 2.166 | 13.668 → 12.757 | 14.263 → 13.352 |
| 6 | 1.302 | 0.741 | 14.960 → 9.503 | 35.247 → 30.329 | 35.877 → 30.959 |

At close 6 for 100 people, traced retained memory fell from 9.463 to 8.086 MB and peak from 9.624 to 8.247 MB. At 1,000 people, traced retained memory fell from 89.381 to 75.331 MB and peak from 91.213 to 77.163 MB. The 1,000-person live event graph was 3.254 MB in either mode. Its published event rows fell from 37.500 to 23.817 MB, with distinct entity-ID tuples dropping from 229,768 to 7,891. These are single traced pairs per population, separate from timing runs.

Earlier traces of the prototype also showed lower close-6 memory at 400 people (35.14 → 31.34 MB retained and 35.77 → 31.97 MB peak). Differences between those runs and the final table reflect different trials and allocation state. The scheduler's stage rollback and transaction candidate copies are temporary on the successful path. The retained measurements include other simulation objects, such as the Ledger and monthly metrics. They are not a measurement of the total temporary allocations made and freed during transaction processing.

A separate close-6 graph walk at 400 people also visited the snapshot mapping backings, other snapshot rows and selected persistent roots. It attributed 0.774 MB to snapshot and event containers, 12.727 MB to other published snapshot values and 0.728 MB of additional reachable objects to the retained adapter cache. The walk also visited the rest of current economic state, metrics, posted journals and transaction outcomes. Those selected roots contributed another 2.64–3.91 MB after removing shared objects already counted. The graph walk is partial and order-dependent, so these categories should not be subtracted from tracemalloc totals to infer untracked objects. Across both shapes, the biggest repeated event allocation was the tuple of formatted entity IDs. The published outer row still occurs once per snapshot.

On the same completed 400-person workload, 20-call batches separated construction and conversion of 3,157 event rows from sorting already projected rows. Raw row generation took approximately 28–29 ms per projection at the median, while sorting those rows took 1.2–1.4 ms. One warm projection trace measured 0.747 → 0.475 MB live traced bytes while the output was retained and 0.773 → 0.533 MB peak. Peak excess over post-return bytes rose from about 27 to 59 KB with the candidate. The new per-projection cache dictionary creates temporary work even as reused tuples reduce retained allocations. This is one isolated observation, with warm caches and allocator state, rather than an allocation count or a process-memory benchmark.

### Verification

The actual adapter matched the projector loaded from `3cb3a6a` across every stage snapshot over six closes at 100 people for seeds 2026 and 2027. The comparison included economic state, metrics, ordered posted and pending journals, balances, outcomes and RNG states. The two seeds produced distinct deterministic trajectories. New regressions test record and nested tuple reuse, replacement, removal, duplicates, dynamic timestamps, snapshot isolation and exact cached-versus-full projection through a failed sale and retry for both seeds. Ledger and inventory reconciled after retry and the sale journal posted exactly once.

The focused snapshot, scheduler and sale-replay run passed 39 tests. The final bounded suite passed 117 tests in 16.41 s, with zero failures and zero skips. It also covered the Ledger, economy, event transactions, spatial population, M3 integration, external trade and banking. Desktop and native GIS tests were outside this headless workload. All 56 original M4/M6 file hashes matched the unchanged distribution manifest. No target-scale initialization or simulation was run.

To repeat the comparison, create a fresh `MinimalEconomySimulation` per sample with `EconomyConfig(population=n, firm_count=n//20, positions_per_firm=8, months=6, seed=2026)` for each population. Compare the original projector with the registered adapter while retaining the same Increment 1 freezer for both, rotate trial order and time construction plus the six `run_month()` calls. For the per-close measurements, accumulate elapsed time around each projector call. Run tracemalloc separately and read it before any ownership walk. The next target is the remaining full-state freezer and outer snapshot row allocations. A future trial should measure how much can be removed while preserving the existing snapshot schema and general freezer safeguards.

## Decision 5 — Share validated event rows and finish the Windows release

The event cache originally reused projections through its nested tuples, but the generic freezer still rebuilt an outer tuple for each event at every stage. The final adapter validates eligible rows once and hands the scheduler a private immutable wrapper. The freezer unwraps it to the original plain tuple, so published snapshots preserve their existing types and complete ordered contents. The wrapper checks every descendant for exact immutable primitives and exact tuples. Other nested values and custom adapters continue through the existing freezer. The Increment 1 fast path now compares exact built-in type identities. Comparing type objects with `in` could invoke custom metaclass equality and admit a mutable value that claimed equality to `int`.

The first trial compared a wrapper prototype against the original projector with the Increment 1 freezer and the Increment 4 adapter. Its 400-person six-close median was 2.578 s versus 3.360 s with Increment 4 alone, and 1,000-person median was 10.306 s versus 12.671 s. At 100 people the prototype rose from 0.720 s to 0.856 s and the ranges overlapped. These trials ran under concurrent build activity. The main reason for retaining the narrower design is the reduction in retained row duplication alongside the bounded medium- and large-workload timings. At 400 people the prototype reduced distinct outer rows from 91,661 to 3,157 and their logical graph from 9.50 MB to 1.01 MB. Whole-run retained Python allocations were 30.40 MB before and 21.73 MB after. This closes the remaining outer-row duplication without reintroducing the earlier rejected generic second-pass freezer or changing transactional semantics.

### Integrated benchmarks

The final benchmark compared the actual working-tree adapter and freezer with both versions loaded from `3cb3a6a`. Three alternating pairs per population used six closes, seed 2026, eight positions per firm and one firm per 20 people. There was a lightweight timer around each projection and close, with no cProfile or tracemalloc in those runs. Construction is included in the six-close times. Concurrent Windows build and test activity affected absolute timings, so these results should be compared within the same batch. The 100-person ranges overlap. Neither this batch nor the native compact tests predict 10,000-person performance.

| People | Original six closes, median (range), s | Final six closes, median (range), s | Original → final close-6 wall, median, s | Original → final close-6 projector, median, s |
| ---: | ---: | ---: | ---: | ---: |
| 100 | 1.0070 (0.6222–1.2053) | 0.7904 (0.6508–0.8921) | 0.2471 → 0.1299 | 0.1073 → 0.0426 |
| 400 | 5.2498 (4.3128–5.6677) | 2.8529 (2.5774–2.9786) | 1.1232 → 0.5263 | 0.4938 → 0.1506 |
| 1,000 | 15.1421 (13.0898–20.3925) | 9.7042 (9.4668–11.1922) | 4.5133 → 1.7962 | 1.6659 → 0.3738 |

The original → final first-close medians were 0.0826 → 0.0977 s, 0.3228 → 0.3157 s and 1.1337 → 1.2409 s at 100, 400 and 1,000 people. The wrapper is aimed at later closes, when the same rows recur across many stages.

In separate cProfile runs at 400 people, scheduler time was 11.550 → 7.272 s, snapshot construction and freezing 7.870 → 3.462 s and the projector within that 3.365 → 1.688 s. Freeze calls declined from about 2.03 million to 220,000. Settlement was 2.742 → 2.871 s, event transactions 2.327 → 2.404 s and Ledger reconciliation 0.793 → 0.837 s. These are overlapping cumulative measurements. Transaction, copying and Ledger code were unchanged. The remaining cost is spread across other parts of state projection, transaction execution and their defensive copies.

A separate traced 400-person run from original code to final code measured 35.768 → 21.656 MB retained and 36.399 → 22.286 MB peak at close 6. The logical graph of retained event rows was 14.960 → 1.007 MB. The live event graph stayed at 1.302 MB and the snapshot event containers at 0.741 MB. This traced pair measures Python allocation and reachable rows, excluding process RSS and the Qt runtime.

### Release checks

- Exact original/final parity held for complete economic state, ordered posted and pending journals, balances, RNG, outcomes and all stage snapshots for seeds 2026 and 2027. Both seeds also passed the injected sale failure, rollback observation and exactly-once retry on a compact two-close run. Ledger and inventory reconciled. The alternate seed produced different valid results.
- Focused scheduler, snapshot and sale replay tests passed 41. The final bounded offscreen suite passed 260, with 4 native WebGL skips, 3 deliberately deselected 10,000-person cases and zero failures. The four selected native Windows WebEngine tests passed separately, including all twelve historical closes of the compact test. Eleven other tests in that native test module were deselected because they were outside the native map selection.
- All 56 original file hashes matched `data/distribution-v1.json`. The manifest also matched the blob at `3cb3a6a`. No target-scale initialization or simulation ran.
- The public release identifier is v1.4. The Python distribution and replay compatibility version remain `0.1.0`, as on v1.3.1. This increment does not change archived result or replay schemas. See the [Windows release instructions](V1_4_WINDOWS_RELEASE.md) for executable placement and verification.
- On the same Windows host, three repeated M4 loads ranged from 1.482 to 1.867 s (median 1.674 s). Twenty-five paired Ward 1 geometry and building-count queries after each load took 0.044–0.059 s (median 0.051 s). In the relocated native executable the first map render was 0.953 s, and the building layer reported 2.330 s to render. These are host-local GIS and rendering measurements, independent of the synthetic population benchmarks.
- PyInstaller 6.22.3 built the 268.40 MiB `UrbanSim.exe` at the repository root using the existing entry point and pinned runtime. The binary passed the native offline diagnostic there and after relocation outside the checkout. The earlier single-file map timeout and the one-folder fallback are recorded in the Windows instructions. Git LFS is required for the executable. The existing M4/M6 directories provide runtime data and retain their original hashes.
