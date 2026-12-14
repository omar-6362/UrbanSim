# v1.3 Spatial foundation implementation record

## Increment A — Existing contracts

The provisional M4 pilot supplies wards 1, 2, 3, 4, 5, 6, 46 and 47, OSM roads and land use, Google Open Buildings footprints, two prepared graphs and ward indicators. Metric geometry uses EPSG:32643. MapLibre consumes derived WGS84 display data. Existing M5 location references can validate ward and optional feature IDs. Neither the M4 sources nor the v1.2.1 workspace supplies production household locations, occupation of footprints, validated transport costs or observed population allocation weights. The prepared road graphs do not establish a complete routing model. See [M4 acceptance](M4_ACCEPTANCE.md) and [M1 contracts](M1_SPECIFICATION.md).

The desktop's immutable month closes support read-only inspection. They are not a persistence format for restarting the engine. Spatial records must be tied to the same run and selected close before they can be represented as historical data in the desktop. The economic worker and GIS worker retain separate ownership.

## Increments B–C — Implemented backend and probe

`src/urbansim/geography/population.py` builds the catalog from the existing M4 loader and uses ward representative points solely as a distance proxy. Each household and firm receives one existing ward ID. Individuals inherit their ward through unique active household membership. Exogenous firm and household weights are separate. Uniform weights are the default, and an explicitly weighted distribution must cover the complete catalog with nonnegative integers and positive total weight. The independent versioned spatial RNG and stable UUID ordering make the allocation reproducible. An entity roster change makes incompatible assignments fail validation rather than silently lose counts.

The read-only projection distinguishes employed residents from jobs at firms. Population, household and firm density use valid projected ward area; unavailable areas give counts only. The radius calculation counts open positions by straight-line distance between ward anchors before skill, hours or wage eligibility. Within-ward anchor distance is zero by construction. These values describe the simulation and simplified geography, rather than measured access, actual commuting, addresses or empirical demographics.

`python Scripts/probe_v13_spatial.py` prints synthetic ward counts, densities, accessibility and timings. `--steps 1` runs one real month first; `--spatial-seed` and `--radius-m` select the spatial seed and proxy radius. Per-ward weights are configured through the Python `AllocationConfig` interface. The probe writes its report to stdout and leaves original project inputs untouched.

## Verification and remaining acceptance

Ten focused tests passed, including the original M4 spatial integration tests and new tests for reproducibility, different spatial seeds, weighted allocation, household inheritance, reconciliation, invalid IDs, density and a 500 m distance boundary.

An initialization-only probe at seed 2026 produced 10,000 individuals, 2,500 households and 500 firms with 20 positions each. M4 load and catalog construction took 1.400 s, engine initialization 0.483 s, allocation 0.0136 s and aggregation 0.0113 s. This is a headless observation. It does not measure browser rendering, GUI responsiveness, memory or full-horizon execution.

A separate headless run completed one of the twelve target months in 44.359 s. Ledger and inventory reconciled with zero failed or rejected events. Post-close aggregation took 0.0180 s. The 2,596 employed residents matched 2,596 workplace jobs across the eight wards.

## Approved monthly publication and labour eligibility

In Configuration → Advanced → Optional modules and scenarios, enable **Synthetic ward allocation** to publish ward totals. The desktop uses uniform allocation and the run seed. Programmatic callers can supply `AllocationConfig` with separate household and firm weights and an explicit ward catalog. **Limit vacancies by ward-anchor distance** is independently off by default. Its initial radius is 1,000 metres and accepts zero. Zero allows vacancies whose representative points coincide. Exactly-on-radius matches are included.

At successful monthly close the engine retains a frozen `PublishedWardSummary` keyed by month, including population, households, firms, employed residents, workplace jobs, open positions, and allocation method, provenance, seed and weights. The desktop worker attaches that value to the published monthly snapshot. The timeline uses the existing history selector, including after cancellation. JSON history and selected-month export include the summary for spatial runs. CSV retains its existing aggregate columns. Spatial runs fingerprint their effective configuration, allocation method and ward anchors. Default runs keep their original fingerprint inputs.

At the existing decisions stage, eligible firms are determined from active household membership and straight-line projected ward anchors. Candidate vacancies outside the radius are removed before the existing skill/hours eligibility and preference ranking. The established wage acceptance, employer scoring, tie-break stream, scheduler and accounting remain in place. Allocation uses its own RNG. The same anchors represent every entity in a ward. The result is a synthetic eligibility constraint rather than a measurement of actual commutes.

The desktop integration below supersedes the original deferral of ward overlays and geographic entity filtering. Road-network routing remains outside the v1.3 scope.

### Verification of the approved changes

The combined spatial and M4 selection passed 13 tests. The final focused spatial selection passed five tests, covering the inclusive 500 m boundary, disabled-filter equivalence to the original seeded engine, same-seed replay, frozen prior totals, timeline selection and JSON provenance. Three native Qt temporal tests passed. The existing `0x8001010d` diagnostic still appeared. A separate native Qt worker smoke loaded the original M4 inputs, enabled a zero-metre radius and published a reconciled 12-person month across the eight wards. A default engine smoke with GeoPandas blocked also reconciled.

The full offscreen regression suite finished with **245 passed, zero failed and two native WebEngine skips** in 99.89 s. The original M4 and M6 data matched their SHA-256 manifest. The earlier target-scale probe predates the enabled radius path.

## Desktop spatial integration

Enable **Synthetic ward allocation** in Configuration and advance the simulation through a monthly close. On the Overview map, use **Published ward overlay** to shade the existing M4 ward polygons by households, people, firms, people per square kilometre, employed residents, workplace jobs or firms per square kilometre. Roads, land use, buildings and ward boundaries keep their existing controls. While an overlay is selected, map clicks prefer ward inspection. Geographic search can still select source infrastructure directly. The map keeps its camera, source layers and selection when the timeline changes.

Click or search for a ward to see its published population, households, firms, employed residents, jobs and open positions, plus available densities. Choose a second ward in the inspector to compare it at the same close. The inspector shortcuts open the existing entity tables with the synthetic ward filter applied. **Show selected entity’s ward on map** returns from a selected table row to its ward. **All wards** clears the filter. A UUID or employment-status search can further narrow the filtered results. Headline dashboard totals cover the whole run area.

The engine captures an immutable UUID-to-ward membership record using the same resolved relationships as the ward totals. The dashboard uses those IDs with the selected close's entity metrics. The MapLibre WebChannel receives only the ward metrics and close date. The retained closes support historical ward counts and entity filtering after cancellation. A close with totals but no membership record has no ward-filtered entity rows. Individual coordinates, addresses and detailed historical positions are unavailable.

The legend uses three equal positive intervals relative to the selected close's maximum and a separate zero class. Count bounds describe integer values, and density bounds are displayed rounded. Compare exact values in the inspector or JSON across dates because colour ranges rescale. Density and firm concentration divide by valid projected ward area. Areas that fail validation leave densities unavailable, while their counts remain visible. These maps describe synthetic allocations across the eight provisional wards.

The existing JSON history and selected-month actions export the ward ID, counts, area, densities, publication date, allocation method, synthetic provenance and effective configuration. Undefined densities export as JSON null. Entity membership indexes stay in memory. The CSV monthly summary retains its existing schema. Capturing memberships adds storage proportional to the number of allocated entities times the number of retained closes.

### Desktop verification

The focused offscreen selection passed six tests. Coverage includes published membership immutability, empty membership handling, ward-to-backend count checks, historical selection after cancellation and selected-month export provenance.

The final native Windows Qt selection passed four tests in 28.70 s. It checked all seven synthetic overlays against the expected per-ward MapLibre colours, count legend bounds, the four original source layers, search, camera and themes, a minimum-size layout, comparison, historical navigation after cancellation and entity-to-ward navigation. The WebChannel transferred aggregate ward values only, and the checked map paths reported zero blocked external requests. The known Windows `0x8001010d` diagnostic recurred during testing.

The isolated full offscreen suite passed **246 tests with three native WebEngine skips** in 103.84 s. An earlier concurrent run hit a `MemoryError` while allocating accounts in an existing target-population test. That test passed in the isolated suite. The original 56 M4 and M6 data files matched the SHA-256 distribution manifest.

A native Windows probe enabled synthetic ward allocation with 10,000 individuals, 500 firms, 20 positions per firm, seed 2026 and a configured 24-month horizon. It initialized in **2.311 s** and published **one close in 43.786 s**. The published totals covered 2,500 households and eight wards. Ledger and inventory reconciled with zero failed or rejected events. Selecting Ward 6 updated the desktop table models in 0.0112 s and showed the expected 1,364 people. The population overlay remained available after cancellation. The filter measurement covers the synchronous model update. The probe did not measure paint latency, memory over a full horizon or completion of all 24 months.

## Final release validation

**Verdict: not ready.** The longest native run published **11 of 12** target-scale closes. December was blocked by a sale that failed before commit. The full-horizon map check was never reached. The validation setup uses 10,000 individuals, 2,500 households, 500 firms, 20 positions per firm, 12 months, seed 2026 and synthetic allocation across the eight original M4 wards. The vacancy radius is disabled for this target scenario. The separate radius tests cover unrestricted, zero, below-boundary and exactly-on-boundary eligibility.

### Target-scale evidence

The uninterrupted native attempt ran for approximately 43 minutes, with the map inspection scheduled after the economic horizon. Every published month reconciled both Ledger and inventory with zero failed or rejected events. Each ward summary matched the independently reconstructed active household membership, firm locations, resident employment, workplace jobs, open positions and valid projected areas. January's published ward summary digest stayed the same throughout the eleven closes. The first six closes matched the earlier native run in monthly state, ordered journals, ward summaries and normalized selected-close JSON.

| 2026 close | Seconds to publish | Cumulative ordered journal records |
| --- | ---: | ---: |
| January | 135.811 | 12,814 |
| February | 133.332 | 26,337 |
| March | 115.584 | 39,908 |
| April | 203.985 | 54,963 |
| May | 273.968 | 70,208 |
| June | 241.977 | 85,459 |
| July | 257.525 | 100,730 |
| August | 235.805 | 115,047 |
| September | 259.489 | 128,403 |
| October | 170.597 | 140,746 |
| November | 197.969 | 152,987 |

December reached the invariants stage, which refused publication after sale `280aa5be-3f35-5178-ae1e-02d7d847d267` failed before commit. The desktop recorded a retry-eligible event with no posted journal reference and an empty reason. The immediate blocker is the failed sale. The original exception class is unavailable, so the process memory sample of 3,678 MiB during December and the copy-heavy settlement profile do not establish that it was a memory allocation error. The event and stage diagnostics now retain the exception class when its message is empty. This changes the displayed reason and preserves the existing retry and accounting behaviour.

The 11 successful closes took 2,226 s of step-to-publication time, or 37 min 6 s. The validation sampler classified 914 of 2,184 worker-stack samples from those closes as copying economic state. The settlement code repeatedly prepares isolated state copies around individual events, and the size of the retained history increases across the run. The native window took 15.223 s to reach the ready map in this attempt, including 1,576.5 ms from MapLibre startup to its first idle. The separate earlier target-scale January overlay checks are described below. There is no December snapshot or validated 12-month rendering latency.

### Earlier target attempts

The first native run initialized in 2.088 s and published five reconciled monthly closes with zero failed or rejected events. The close checks independently rebuilt ward assignment and totals from the paused engine state, including active household inheritance, resident employment, workplace jobs, open vacancies and density denominators. They also checked that the earliest published summary was unchanged at subsequent closes.

| 2026 close | Seconds to publish | Employed residents and workplace jobs, each across the full area | Cumulative ordered journal records |
| --- | ---: | ---: | ---: |
| January | 44.401 | 2,596 | 12,814 |
| February | 59.798 | 3,291 | 26,337 |
| March | 90.311 | 3,334 | 39,908 |
| April | 144.100 | 4,818 | 54,963 |
| May | 157.274 | 5,008 | 70,208 |

The command session ended with month six in progress and no recorded June close. Windows still showed progress through settlement beforehand. Native process samples reached approximately 2,744 MiB private memory by month five on the shared host. A subsequent invocation stopped before the map became ready with Windows status `0xc000041d` after reporting `0x8001010d` and an access violation. The isolated follow-up records every close to disk and samples the worker stack while the next close is executing.

The isolated follow-up reproduced the first five closes exactly in monthly state, ordered cumulative journal, ward summary and selected-close JSON. It also published June in 137.387 s, bringing the cumulative journal to 85,459 records. July then entered Failed with an empty exception message. The most frequent named stack sample in aggregate during the completed months was economic-state copying in settlement. Snapshot retention also grew across monthly stages. Since the worker omitted the exception type for empty messages, the precise exception from that attempt is unavailable.

The close worker now reports the exception class when the message is empty. An injected `MemoryError` regression test verified that the status became Failed, the diagnostic named the exception and stage, and no close was published. The snapshot projector now shares identical immutable UUID and timestamp strings across retained stages. A controlled test using a 240-person state after two closes verified equal snapshot values against the previous projector. Eight retained projections used **1,940,540 traced bytes**, down from **5,595,150** (65.3% lower). This measures retained projection allocations rather than peak desktop memory. Scheduler order, snapshot values and retention, event transactions, and economic rules are unchanged. [Python string interning](https://docs.python.org/3.13/library/sys.html#sys.intern)

The first run with the memory change reproduced January through April exactly. It took 84.238, 99.294, 114.245 and 169.957 s respectively to publish those closes. During April settlement, a process sample measured 1,373 MiB private memory, compared with roughly 2 GiB at a similar stage in the preceding run. The log stops during May settlement without a worker failure record or terminal exit status. The process was gone when monitoring resumed. These four closes verify the change through April. The validated published records provide read-only history, so a new target run starts from the same configuration and seed.

The first run observed 6.202 s from showing the native window to a ready map. MapLibre reported 684.9 ms from its own startup to first idle. The isolated follow-up observed 5.538 s and 802.5 ms respectively. These are startup measurements with an existing derived display cache. After closes two through six, the historical January overlay took **60–91 ms** from timeline selection until the page confirmed the requested published month, a loaded map and two browser animation frames. This measures interaction latency up to a browser frame check.

### Reproducibility, compatibility and diagnostics

Two independent compact worker runs each published all 12 closes with a configuration of 100 people, 10 firms, 20 positions per firm and seed 2026. They matched in allocation, monthly economic state digests, 1,661 ordered journal records, ward summaries and full JSON export content and provenance after removing the generated run IDs and export timestamps. Seed 2027 changed the ward choices and completed all twelve reconciled closes with 1,491 ordered journal records. No run had failed or rejected events.

The first regression pass recorded 14 focused tests, eight native Windows tests and a full offscreen result of 247 passed with three native WebEngine skips. The offline smoke passed with four local source layers, Ward 1 selection, two reconciled closes and all four saved M6 scenarios. Browser hostname resolution was disabled and the app interceptor reported no blocked external requests. The original 56 files matched the existing SHA-256 manifest. The original checkpoint validator accepted all 20 pairs using their archived configuration, and the archive was read in place.

Before the December diagnostic adjustment, the focused suite passed **15 tests**, the full offscreen suite passed **248 tests with three native WebEngine skips**, and the relevant native Windows selection passed **eight tests**. The M4/M6 SHA-256 check passed again.

After the diagnostic adjustment, **19 focused economic and worker tests passed**. One full offscreen invocation stalled without a test result. The isolated verbose offscreen rerun with Chromium GPU use disabled completed with **249 passed and three native WebEngine skips** in 123.39 s. The new regression verified that the original explanatory error message and the class of a message-less `MemoryError` are both retained through the existing failed-event and retry paths.

A subsequent target run reproduced the first four closes again. In that run, the validation hook for January exceeded its browser-frame deadline while the engine was paused after April. That probe stopped before the next step. The follow-up uses the same configuration, records every economic close before undertaking the complete historical map inspection, and reports rendering failures separately.

The native suite and standalone offline smoke both emitted the WebEngine profile teardown warning. The map shutdown now asynchronously deletes the map view and its page before closing the window that owns the profile. Two subsequent native tests passed and the warning did not recur in those tests. Qt requires the caller to keep a custom profile alive for the page's lifetime. [Qt WebEngine page ownership](https://doc.qt.io/qt-6.11/qwebenginepage.html)

Windows resolves `0x8001010d` to `RPC_E_CANTCALLOUT_ININPUTSYNCCALL`. Both a cold offline smoke and one that imported GeoPandas before starting Qt emitted it and completed successfully. The nine-test native selection also passed with the diagnostic present. None of those three runs emitted the profile teardown warning after the page-lifetime fix. One earlier failed invocation reported the same COM diagnostic before an access violation, and an isolated rerun opened the map successfully. The co-occurrence does not establish a causal relationship. The responsible component and crash reproduction conditions remain unresolved.

## Bounded release verification on 15 December 2026

The clean starting checkout was `master` at `891c9e264abfa502bb9bae22ba017e4a5a241ec1`. The upstream and a live read-only GitHub reference lookup matched. The verification used compact fixtures and original data. It excluded the 10,000-person workload.

- **Verified | Compact December sale and close.** The sale builds a four-entry journal and prepares inventory, demand and event-history updates on an isolated candidate. The event transaction validates available cash and posts the balanced journal before installing the candidate. An injected message-less `MemoryError` after sale candidate preparation left no journal for that sale and no inventory, fulfilled-demand or event-history effects. The month-close invariants rejected publication while the retry was outstanding. After one successful retry, the compact December close reconciled Ledger and inventory and published ward totals that matched the underlying allocation, households, firms, resident employment, workplace jobs and vacancies. It retained one failed attempt and zero rejections. The underlying transaction outcome now also retains the exception type for empty messages, matching the existing desktop event diagnostic. The diagnostic change preserves commit, retry and rejection behaviour.
- **Verified | Compact native history.** Five native Windows tests passed. A run with 24 individuals, eight firms and three positions per firm generated all 12 monthly closes from January through December 2026. The test selected each close and checked the population overlay and its month label in the loaded MapLibre page. People, household and firm table counts for the selected ward matched each close's published summary. The native selection also covered the individual synthetic layers, the four offline layers, theme changes, empty publication, cancellation and page-before-profile shutdown. These results cover compact synthetic ward data over the existing offline M4 geography.
- **Partially verified | Target evidence.** The archived evidence contains January–November timings, counts and comparison digests. It contains no replayable historical snapshots or original December exception. The earlier January browser-frame observations remain valid for that earlier run. The current compact replay does not establish the target December cause or a native map pass across the target horizon.
- **Partially verified | Windows COM diagnostic.** The current cold and GeoPandas-preloaded offline smoke processes both exited successfully with all four local layers visible, two reconciled closes and no blocked external requests. Neither printed `0x8001010d` or the profile teardown warning. Earlier cold and preloaded runs emitted the COM code in the startup event loop while still passing, and one earlier startup crash followed the code with a separate access violation. The logs locate the observed diagnostic to startup in those runs, but they do not identify the originating native component or establish a cause of the crash. The teardown fix addresses the separate profile-lifetime warning.
- **Verified | Original data.** All 56 original M4/M6 files matched the existing SHA-256 manifest. The original checkpoint validator accepted all 20 M6 pairs using the archived configuration. Verification read the files in place.
- **Verified | Regression.** The initial focused transaction selection passed 19 tests. The final offscreen suite passed **247 tests**, skipped four native-only rendering cases and deselected the three cases that initialize 10,000 people. The offscreen suite ran with Chromium GPU use disabled. No 10,000-person initialization or simulation ran in this verification.

**Release verdict remains not ready.** The target sale's underlying exception and December close remain unverified. A bounded reproduction of the original failure would require a replayable state near that sale or a diagnostic record identifying the original exception and inputs. A full target historical map pass also requires the target monthly snapshots. The existing records are insufficient for either gate.

## Replayable sale failure capture

The transaction manager reports the failure phase while it still holds the state lock. The simulation keeps the first sale failure with no posted sale journal in memory. Once captured, additional sales do not replace it. The capture stores the original exception module, type, message and formatted traceback, including an empty message. It distinguishes input copying, preparation, candidate copying, pre-commit checks, validation, journal checking or staging, and the call to Ledger posting. Journal status before the attempt and after failure distinguishes an absent journal from a pending journal. The committed economic state is untouched on these captured paths. Posted failures still follow the existing recovery-required rules.

The artifact contains the resolved sale quantity and amount in integer paise, current product price, available inventory, demand and fulfilment, the involved entity and household IDs, firm provenance, the four-entry journal, and the relevant account definitions and balances. It also records the run seed, configuration fingerprint, software and configuration versions, month, event fingerprint and pre-attempt state version. The resolved plan carries the allocation result. Preparation and posting use no random draws, so the artifact carries no RNG state. Earlier allocation decisions and other events remain outside the capture. Collection projects a single sale after failure without copying the economy or writing a file. If collection fails, the original exception continues through the existing handler and the capture error is logged.

After a failure, use **File → Export sale failure** before initializing another run. The action works when the failing month is the first month. It saves versioned JSON through the existing asynchronous export path. Tracebacks may include local filesystem paths. Replay from the checkout with the project interpreter.

    .venv\Scripts\python.exe -m urbansim.economy.sale_replay path\to\urbansim-sale-failure.json

Replay reconstructs the affected stock and demand, the firm reference, and the touched accounts. A synthetic balanced opening journal establishes the captured balances, and a captured pending sale journal is restored when present. Replay uses the shared sale preparation and cash check and the real transaction manager and Ledger. The CLI reports whether a failure matched the recorded exception module, type, message and phase. A successful comparison verifies the deterministic sale transition on the captured dependency set. The opening journals and state version in replay belong to an isolated ledger. The process cannot recreate the full run, concurrent activity, the original runtime memory conditions, or external faults. If a captured runtime fault does not recur, the CLI reports that the recorded failure did not match. Incomplete or unsupported contexts are reported explicitly.

Compact checks covered independent-process reproduction of an inventory exception, capture of a message-less injected preparation exception, successful isolated replay and idempotency, a pending journal after an injected posting exception, original-run retry, missing dependencies, and desktop export before any close. The earlier target artifacts still contain comparison digests and a failure report. They do not contain this versioned capture or the original December exception. There was no target-scale initialization or simulation in this increment. The release verdict remains **not ready**.

The focused offscreen selection passed **97 tests**, including the comparison of successful state, close metrics, metadata and ordered journals with and without failure observation. All 56 original M4/M6 files matched their SHA-256 manifest. A controlled timing comparison used 32 samples per condition with 24 people and four firms. Median month execution was 24.426 ms without the observer and 23.549 ms with it. These compact timings do not establish a speed improvement. An isolated invalid sale took a median 0.105 ms without observation and 1.128 ms with capture. The resulting sample JSON was 4,240 bytes. Export time was outside the measurement.
