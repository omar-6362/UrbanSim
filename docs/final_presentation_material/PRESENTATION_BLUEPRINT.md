# UrbanSim presentation blueprint

**Format** Twelve slides for an undergraduate CS defence. Put one main claim and one primary visual on each slide. Use the suggested narration for detail. Keep scenario, units, provenance and acceptance scope in small figure captions. This package contains research and original assets for the later deck.

Use the [evidence register](TECHNICAL_EVIDENCE_REGISTER.md), [visual catalog](VISUAL_ASSET_CATALOG.md) and [source index](SOURCE_INDEX.md) to resolve the E, A and S references. Put the college-approved degree, course, roster and guide on the title slide after confirmation.

## 1. UrbanSim and the problem

**Objective** Set up an engineering question the audience can follow.

**On slide**

- How do individual decisions, contracts and stock constraints produce the city-level totals we see?
- How can an operator trace a result back to a reproducible monthly close?
- UrbanSim builds a synthetic economy and uses a provisional Bengaluru South GIS pilot.

**Technical explanation** Each committed event can affect specific agents, accounts or physical quantities. Aggregates are computed from those records and exposed after close. The city map supplies source geometry and an explicit spatial reference for optional synthetic assignments.

**Evidence** Eight provisional wards. The default model is 100 individuals and a 12-month configured horizon [E1, E2].

**Visual** A06, the offline pilot map, with synthetic model scope stated separately in the title area. Keep a clean crop that retains attribution.

**Sources** S01–S03, S06, S10.

**Speaker notes** “A table of totals can show employment changing, but it cannot explain who was eligible, which job was accepted, or why a sale could not settle. We model those mechanisms as inspectable transactions and state changes. Bengaluru supplies the study geography.”

## 2. Objectives and delivery through v1.3

**Objective** Make the deliverables and status visible early.

**On slide**

- M0–M3 established the specification, economic runtime and institutional extensions.
- M4–M7 added validated GIS inputs, bounded adaptation, paired experiments and the desktop.
- v1.2 improved desktop coverage. v1.2.1 added published-history workflows. v1.3 connects optional synthetic ward assignments to published closes.

**Technical explanation** Read the milestone timeline as engineering history. The 65-page report is the academic baseline. The local v1.3 development record and implementation determine current spatial status. The v1.3 features have test evidence and target-scale release acceptance remains open.

**Evidence** v1.2.1 is the local Git HEAD commit label, 931f8ea. Latest documented v1.3 suite is 248 passed and three native-only skips [E7, E12].

**Visual** Build a simple milestone strip in the eventual deck. Show M0→M7 as grouped milestones, followed by three release labels. Use the headline “Full target horizon pending” near v1.3.

**Sources** S01, S02, S09, S10.

**Speaker notes** “The key change across versions is the inspected state. The app first displayed the economy, then kept immutable closes, and then attached ward aggregates and memberships to those same closes. The final release gate is separate from those completed features.”

## 3. Agents, relationships and the semi-open economy

**Objective** Give faculty a map of the entities and model boundary.

**On slide**

- Individuals decide and work. Households record memberships and explicit financial relationships.
- Firms post vacancies, produce a single staple good, hold inventory and sell against affordable demand.
- Optional representative bank, government and an aggregate external sector interact through configured rules.

**Technical explanation** An employment record connects an individual, firm and vacancy. Household membership alone neither pools money nor creates a purchase. Open positions are firm records. Firm inventories are physical units. Banking and fiscal quantities are held in separate accounts. The external sector models configured flows and foreign settlement rather than a full FX market.

**Evidence** Default configuration uses 100 individuals, 10 firms, five positions per firm and 12 months [E1]. Counts are configured model inputs.

**Visual** A02 economic interactions. Highlight individual–firm–market, and explain optional institutions in narration.

**Sources** S01 pp. 31–38, S03–S05.

**Speaker notes** “The person is the decision maker. The household records how people are related, where the household is synthetically assigned when enabled, and any explicit contribution. A job joins a person, firm and vacancy. The bank and government can affect outcomes through rules we can inspect.”

## 4. Architecture and one simulation month

**Objective** Trace configuration to an immutable result.

**On slide**

- PySide6 controls call the simulation worker. GIS and experiment work follow separate paths.
- The scheduler orders information, decisions, submission, validation, interactions, scheduled events, settlement, state update, invariants and close.
- A published close drives dashboards, timeline and supported exports.

**Technical explanation** The economic engine owns its live state and Ledger. The scheduler orders queued events by UTC timestamp, priority and numeric event UUID, and uses named RNGs. Labour, production and trade handlers act at defined stages. v1.3 optionally computes the published ward summary from resolved relationships at the close. MapLibre consumes WGS84 display data and an aggregate selected-month payload. The GUI remains a view of published records.

**Evidence** Ten scheduler stages. Metrics and UI publication are additional steps in A03. Default replay and v1.3 compact replay evidence [E3, E11].

**Visual** Use A01 for architecture with a scoped caption identifying it as the baseline. Add the v1.3 arrow “published ward summary → selected-close overlay” when building the final deck. A03 is the alternate visual or an animated reveal.

**Sources** S01 pp. 25–30, 43–48, S04, S08, S10–S12.

**Speaker notes** “Timing and economics are separate. The scheduler runs the month. Domain services determine decisions and effects. The UI waits for a published close, so scrubbing or exporting a prior month does not execute that month again.”

## 5. Economic mechanisms and the accounting guarantee

**Objective** Demonstrate both behavioural and engineering correctness.

**On slide**

- Vacancy eligibility, reservation-wage acceptance, employer ranking and payroll feasibility.
- Employed labour → output and inventory. Posted price and cash → affordable demand. Finite stock → rationing.
- Candidate state and double-entry journal are validated before publication.

**Technical explanation** The optional v1.3 radius prefilters vacancies. Then skill/hours, existing acceptance and matching rules apply. Firms produce from hours and productivity under capacity. Under shortage, proportional allocation uses integer largest remainders and stable UUID order. In the Ledger, debit and credit totals agree in paise. Pending entries do not change balances. event_transaction.py coordinates commits within one process. Pre-post failures can be classified and retried, while previously posted events remain facts. A representative firm loan creates counterpart loan and deposit entries. Government wage-tax assessment and collection are separate.

**Evidence** For a compact replay-based example, 1,558 ordered posted transactions matched across two complete default runs [E3]. Use as an example, not a universal workload count.

**Visual** A04 Ledger lifecycle with one spoken sale or loan example. Keep A05 rollback available for questions. A02 remains a useful backup for the goods flow.

**Sources** S01 pp. 31–38, S04, S05, S11.

**Speaker notes** “A sale has a physical effect and a monetary effect. Inventory decreases and cash moves via balanced entries. We validate the proposed effects before committing. This is a process-local guarantee, so a completed posting is not automatically undone when a later event fails.”

## 6. Bengaluru South GIS foundation

**Objective** Establish what comes from geographic source data.

**On slide**

- Provisional wards 1–6, 46 and 47.
- Four source layers for ward boundaries, roads, land use and footprints.
- EPSG:32643 for metric queries and area. WGS84 for MapLibre display.

**Technical explanation** The M4 pipeline validates prepared geographic inputs, records source identities and provides projected queries and a separate display cache. Two prepared road graphs represent topology and directed arcs. Footprints carry geometry and source attributes and do not give surveyed occupancy. Attribution and unresolved ward/indicator reuse terms matter when sharing data.

**Evidence** About 5.81 km², 1,906 roads, 349 land-use polygons, 26,615 footprints, 6,340 topology edges and 12,181 routing arcs [E2]. Keep the distinction between features and graph edges.

**Visual** A06 map for the main slide or A07 pipeline. A06 contains source-feature views from the earlier desktop, without a v1.3 synthetic overlay.

**Sources** S01 pp. 39–42, S06, S08, S14.

**Speaker notes** “We use projected coordinates for metres and area, then transform display geometries. A source feature stays a source feature. The later ward allocation is a separate synthetic layer, and the road graphs are not a demonstrated routing engine for labour.”

## 7. v1.3 synthetic allocation and spatial labour eligibility

**Objective** Explain the new geography-to-economy link precisely.

**On slide**

- Seeded household and firm draws assign one pilot ward each. Individuals inherit the active household ward.
- Uniform allocation in the desktop. Separate explicit household and firm weights through the programmatic configuration.
- Optional inclusive straight-line radius between projected ward representative points.

**Technical explanation** Source ward IDs and sorted stable entity IDs feed independent named household and firm draws, separated from the economic RNG. Complete weight vectors use nonnegative integers and require a positive total. One unambiguous active membership is required for each person. For vacancy eligibility, use d = hypot(Δx, Δy) and retain candidates with d ≤ radius. Radius is independently disabled by default. When enabled, the UI starts with 1,000 m and accepts zero. Zero permits coincident anchors. Vacancy eligibility then continues through the original rules. A separate accessible-vacancies measure counts open positions before skill, hours and wage criteria.

**Evidence** Eight supported pilot wards. Automated tests exercise an inclusive 500 m boundary, zero, disabled-filter equivalence and same-seed behaviour [E2, E8]. These are boundary tests, not measures of actual access.

**Visual** Draw a labelled conceptual diagram in the final deck with two representative points and a radius. Use A07 as the verified GIS source background and the read-only headless probe for exact synthetic initial counts if useful [E9]. Avoid physical addresses or simulated point markers.

**Sources** S06, S10 §B–C and approved publication/eligibility, S11.

**Speaker notes** “We model ward membership. All entities in a ward share one representative point for this optional distance proxy. Geography can remove vacancy candidates, and the existing skill, wage and employer rules still decide the outcome. Roads and travel times are outside this path.”

## 8. Published ward intelligence and desktop demo

**Objective** Show the link between the map, selected close and exported evidence.

**On slide**

- Enable synthetic ward allocation, Step, choose an overlay, select and compare two wards.
- Distinguish employed residents by household ward from workplace jobs and open positions by firm ward.
- Change the historical month or filter entities by ward. Export the selected close as JSON.

**Technical explanation** The engine retains immutable per-close totals and typed UUID-to-ward memberships. The browser receives totals and month only. Memberships enable historical filters within retained snapshots and stay in memory. Counts can remain valid when density is undefined. Colour bands are rescaled to the maximum in the selected close, so compare exact inspector or JSON values across months. JSON includes approved configuration, synthetic provenance and ward metrics, with null for unavailable density. CSV keeps its aggregate schema.

**Evidence** Seven overlays [E8]. Earlier Ward 6 probe showed 1,364 people and 0.0112 s synchronous table-model update [E10]. That is not map paint latency.

**Visual** Use A08 with a v1.2.1 label as a timeline fallback. Prefer a genuine compact v1.3 capture or live demonstration showing the “Synthetic” legend, selected month and a comparative inspector. See visual gaps A16–A18.

**Sources** S08, S09, S10 desktop integration, S12.

**Speaker notes** “This close can be selected again even after cancellation. Two wards are compared on the same close. The browser receives only totals. The app retains the membership IDs for tables, and the spatial JSON exports scope and aggregates.”

## 9. Adaptation and controlled experiments

**Objective** Explain how the model was interrogated and what the observations mean.

**On slide**

- M5 applies a bounded one-unit reduction in individual preferred consumption when the previous-month condition is met.
- M6 compares baseline and treatment using four scenarios and five matched seeds.
- The production constraint lowered production by a mean 529.8 units over 12 months, paired range −549 to −491 units.

**Technical explanation** M5 checks prior-month unmet affordable demand, skips cases where affordability was binding or an applicable nonzero demand or financial shock was present, and respects the lower bound. It requires a prior price observation when dynamic pricing is active and records why each preference changed. The test case keeps the direct fulfilment cap. M6 holds initial conditions constant within pairs and uses validated completed-pair checkpoints, canonical settings and ordered data. Demand, supply and financial shocks were activated in months 4–6. The fiscal treatment compares 0 versus 500 bp wage tax.

**Evidence** M5 had 15 logged downward updates and four monthly units fulfilled in both arms. M6 has 20 scenario-seed pairs, 480 published arm-month records, all reconciled. The range is observed min–max across five seeds [E4–E6].

**Visual** A10 M6 paired-effects chart. Put independent units and the meaning of bars in the caption. Keep A11 experiment flow or A14 M5 rule as backup.

**Sources** S01 pp. 53–57, S07, S13.

**Speaker notes** “The adaptive arm wanted fewer units, but actual fulfilment stayed at four per month. That is a behavioural change, not a welfare result. The M6 plot compares treatment minus baseline under matching seeds, rather than comparing different initial cities.”

## 10. Verification and scale evidence

**Objective** Show the strongest test and performance evidence with scope.

**On slide**

- 248 passed, three native-only skips in the documented final offscreen regression. Eight checks in its relevant Windows native selection.
- Target native follow-up published six of 12 months at 10,000 individuals, 2,500 households and 500 firms.
- The repeated first five closes matched. All 56 original M4/M6 files matched SHA-256.

**Technical explanation** Target 12-month validation uses seed 2026, 20 positions per firm, spatial allocation enabled and vacancy radius disabled. Preserve the separate one-close 24-month probe. Cite times to publication, which are workload and host samples. Compact v1.3 runs completed 12/12, at 100 people and 10 firms with 20 positions per firm. The package independently re-ran 14 focused spatial tests and checked original archive arithmetic and file hashes.

**Evidence** [E7–E14]. If showing one headline timing, label 43.786 s as the single published close of the earlier 24-month native probe. The later follow-up published June in 137.387 s. Do not splice timings to make one run series.

**Visual** One table with columns for compact 12/12, earlier 1/24 and later 6/12, plus a small line of regression evidence. Prefer this to an unqualified speed graph. A12 is an actual default run trajectory for backup, with five rather than 20 positions per firm.

**Sources** S01 pp. 49–57, S09–S10, S13, S15.

**Speaker notes** “The latest target evidence is six committed months. The smaller runs did complete their horizon twice. We do have a historical-overlay latency sample, and we also have a later frame deadline miss. That is why target-scale interactive acceptance remains open.”

## 11. Limitations and acceptance gates

**Objective** Explain what the evidence can support and what work remains.

**On slide**

- Synthetic ward membership and economic parameters. Provisional eight-ward boundaries.
- Straight-line anchor filtering. No route choice or measured commuting costs.
- Read-only retained closes. No live checkout from an old close. Trained ML was deferred.
- Full target horizon, repeatable rendering latency and Windows crash diagnosis remain open.

**Technical explanation** The map reports simulated counts over projected area. It is not a demographic estimate. History retains selected totals, memberships and inspectable economic records, with no detailed historic locations or crash-safe engine restoration. The latest 60–91 ms historical sample reaches a browser frame check, and a subsequent run missed a frame deadline. The COM diagnostic appeared even in successful tests, so causality is unresolved.

**Evidence** [E12–E14]. Add the memory sample and exact warning/error codes only if asked. Scope teammate claims to the record.

**Visual** Four-row evidence-versus-next-check matrix from [limitations](LIMITATIONS_AND_FUTURE_WORK.md). Use exact limitation labels.

**Sources** S01 pp. 58–59, S06, S07, S09, S10.

**Speaker notes** “We verified this mechanism at ward resolution. Empirical calibration, addresses and travel modelling would need additional authorised sources and model validation. We also distinguish committed history from a live state you can restart.”

## 12. Conclusion and future work

**Objective** Close with the defensible contribution and readiness status.

**On slide**

- Traceable, deterministic monthly economy with auditable payments and stock movements.
- v1.3 adds repeatable spatial allocation, optional vacancy filtering and inspectable published ward outcomes.
- Next acceptance priorities are a full target run, a reproducible rendering test and independent Windows checks.

**Technical explanation** The contribution spans model rules, accounting invariants, GIS processing and the publication interface. Scientific claims extend to controlled synthetic experiments. The evidence supports a project defence and compact demonstration. Final target-scale release acceptance is pending.

**Evidence** Cite 248/3, 56 matched file hashes and six of 12 target closes as individually scoped results [E12–E14].

**Visual** A compact three-step recap “Configure → Commit → Inspect” with one small labelled evidence strip in the eventual deck. Keep A04 and A06 available for discussion.

**Sources** S01, S10, S13, S15.

**Speaker notes** “The most important result is the trace from a configured individual decision to a balanced event and then to a defensible aggregate, including where it is assigned synthetically. The next validation work is a complete target-scale cycle with observable performance.”

## Demo fallback and viva prompts

- Run a short two-month compact scenario, not the target run, for the live defence. Preserve selected and latest month labels, compare two wards at the same close, then show one exported ward record.
- If native map startup is unreliable, use A06 for the M4 study area and A08 for historical navigation. Explain v1.3 against code, tests and the recorded probe. Do not claim those screenshots show the new overlay.
- Expect questions about why no SQL recovery, why anonymous ward anchors, different resident/workplace counts, how matching uses the radius, what makes a rerun comparable, and why fixing a teardown warning did not establish the crash cause.
