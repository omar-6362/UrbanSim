# UrbanSim v1.2 Phase 3 implementation

## Delivered scope

| Part | Desktop behavior and reused interfaces |
|---|---|
| A. Finance | Government and Finance now offers active-worker pages for bank position, paired deposit accounts, contracts, government records, accounts and posted journals. `bank_position`, `Ledger.get_account`, `get_transaction`, `balance_paise` and bounded account/journal page readers supply the data. Account ownership comes from explicit entity and deposit references. A journal lookup shows its entries, reversal links and linked domain events when present. Government month-close rows remain the original engine-authored fiscal actuals. A boundary lookup also shows Treasury funding, outstanding tax, budget and debt-holder counterpart records. |
| B. Operations | The finance panel confirms commands with full UUIDs and integer-paise inputs. Worker validation checks run identity, submitted close count, scheduler stage, opening metric context, execution status and pending retries. The command token deduplicates delivery. Sequence, inputs, accepted or rejected outcome and available event and journal IDs are retained for reporting. |
| C. Scenarios | Advanced settings support configured banking, fiscal budgets and recipients, existing dynamic pricing, multiple demand/supply/financial shocks, one-currency trade and default-off bounded adaptation. Typed engine objects remain authoritative. Close-time views show applications, trade in foreign minor units and converted paise, plus the first 25 committed adaptation updates. The finance lookup pages retained adaptation changes by entity UUID. |
| D. Experiments | The archived M6 view remains the initial source. The user M6 source runs one official scenario or all four, and the M5 source runs a matched single-seed comparison. One dedicated Qt job is active at a time. It builds user result tables outside the GUI event loop and reuses the existing chart and table presentation. |
| E. Provenance | Existing simulation exports retain their layout and add typed banking, trade and shock settings, ordered financial command records, and monthly adaptation summaries. User M6 exports carry identity, settings, pair status, reused checkpoint provenance and validation. M5 exports carry both matched configurations, monthly demand differences, updates and reconciliation flags. These are report exports. The experiment checkpoint format is separate. |

## Financial boundaries

- Loan origination and defaulted-loan recovery use the scheduler clock at idle pre-month boundaries. Commands submitted during an in-flight pause are refused. The expected completed-month count protects queued commands from crossing boundaries. Posted transactions and event ordering remain under the existing engine APIs.
- Manual procurement, household transfers and government debt issuance are setup actions only. They require the scheduler clock and fiscal active month to agree before opening cash is captured. Later fiscal settlement and debt service are handled inside the existing monthly stages. A manual setup payment cannot duplicate scheduled payments of that type or a previous setup payment to that recipient.
- Setup debt accepts firm, household and bank holder references. Individual funding is excluded because it would precede the capture of individual opening cash used for the net-saving metric. General post-close fiscal commands, complete legacy per-account balance history, interbank activity and a desktop retry command remain outside this release.
- The bounded finance pages represent active worker state. Historical economic metrics and fiscal actuals remain available in their month selector. The bank's reserve requirement and assets-versus-deposits check are model safeguards.

## Cancellation and resume

The existing M6 progress callback provides cancellation checkpoints before pairs, at arm initialization boundaries and after completed months. M5 uses an optional equivalent callback at matched-month boundaries. A cancelled M6 invocation retains finished pair artifacts and does not publish aggregate results for an incomplete matrix. A dedicated user directory has a request descriptor and an exclusive running marker. Resume verifies the same settings, scenario set and seeds, and verifies the sidecar, SHA-256 digest, actual dates, arm settings and stored reconciliation fields for each reused pair. A damaged checkpoint is reported and the user can preserve it for investigation. The application data tree is excluded from experiment output. Jobs are cancelled cooperatively on window closure.

## Verification

- Full offscreen suite: **228 passed, 2 skipped** in 131.40 seconds. The skips were the native Qt WebEngine checks. The additional targeted dynamic-pricing assertion also passed.
- Final native Windows selection: **28 passed** in 150.18 seconds. It covered both themes, MapLibre layer and feature interactions, schematic extrusion, Phase 2 inspection and diagnostics, and experiment shutdown. Windows emitted diagnostic `0x8001010d` during the native run and pytest exited successfully.
- The compact desktop M6 test used six individuals, one firm and one position, seed 2026, production constraint, 12 months per arm, official shock settings and no map in the experiment widget. In the native Windows invocation it published in **3.090 s**, with 135 timer heartbeats at a nominal 20 ms interval and a measured maximum gap of **0.094 s**.
- The focused M6 test interrupted the second seed during an incomplete pair. Resume reused the first valid checkpoint and produced byte-identical convention output files to an uninterrupted direct-run reference. The M5 test checks both arms and committed parameter records against the direct matched runner.
- Distribution verification matched the original M4 inputs and M6 archive against the SHA-256 manifest. All 20 archived checkpoints also passed the strengthened compatibility and integrity checks. The Phase 2 seeded baseline test compares the desktop worker's first month and ordered journals with the direct engine. A full target-scale horizon was outside this verification run.

## Changed files

- Desktop: `module_settings.py`, `financial_inspection.py`, `finance_panel.py`, `experiment_worker.py`, `experiment_controls.py`, `dashboard_views.py`, `main_window.py`, `simulation_worker.py` and `exports.py`.
- Backend interfaces: `finance/ledger.py` adds read-only bounded pages. `economy/experiments.py` adds M5 progress and strengthens existing M6 checkpoint validation. Monthly processing and financial contracts are preserved.
- Tests: `test_v12_phase3.py`, and explicit starting-theme setup and a compact-layout assertion message in `test_desktop_foundation.py`.
- Documentation: this record, the capability matrix and the v1.2 implementation plan.
