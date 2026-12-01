# Implementation and validation

## Implementation profile

The package targets Python `>=3.13,<3.14`; the project dependency list includes NumPy, pandas, SciPy and Matplotlib, with pytest in the development extra. The active simulation code uses Python dataclasses, UUID identities, standard-library random streams, typed records and pytest. `EconomyConfig` defaults to 100 individuals, 10 firms and 12 months. These are configuration defaults, not population observations.

## Recorded acceptance evidence

The supplied verified M3 completion result is **168 tests passed**. Treat this as the recorded M3 acceptance result; package preparation did not rerun the full suite. Test files present cover:

| Test file | Main coverage area |
|---|---|
| `test_money.py`, `test_ledger.py` | integer money, balanced journals, derived balances, reversal and invariants |
| `test_event_transaction.py` | state/ledger event commit, rejection, retry and failure boundary |
| `test_scheduler.py` | monthly stages, deterministic ordering, lifecycle, RNG, snapshots and closes |
| `test_economy.py` | M2 population, labor, production, market, metrics, reproducibility |
| `test_banking.py` | deposits, firm loans, installments, interest, arrears/default/recovery, balance sheet |
| `test_government.py` | taxation, procurement/transfers, borrowing, debt service, fiscal records |
| `test_external_trade.py` | trade planning, FX records, physical quantities and settlement separation |
| `test_shocks.py` | shock validation, targets, durations, overlap and zero-shock compatibility |
| `test_m3_accounting_contracts.py` | opening positions, deposits/debt claims and bank identity |
| `test_m3_integration.py` | cross-domain runs, accounting/physical checks, repeatability |
| `test_proposals.py`, `test_coordination.py` | proposal and generic state-effect support contracts |

Coverage statements reflect filenames and implementation inspection, not a fresh test execution or line-coverage report.

## Validation distinctions

- **Accounting correctness tests** check journal constraints and reconciliations; this is not audit certification.
- **Simulation invariants** check model contracts under tested configurations; they do not prove real-world validity.
- **Seed replay** checks deterministic equality for selected state/configuration outputs; it is not evidence of empirical fit.
- **Recorded M3 completion**: 168 passing tests, supplied as verified result. The default M2 run has a documented 100/10/12 configuration. This package-preparation session did not complete a fresh default run; an attempted default-run command produced no output and was stopped after an extended wait. A compact 8-individual/2-firm/2-month run did complete and reported monthly employment/production/sales `(2,15,15)` in both months; this is only a small-run illustration, not acceptance evidence.

## Demonstration chart

`Diagrams_and_Visuals/Charts/generate_demo_chart.py` reproducibly runs the compact configuration and writes a chart/CSV of employment, production and sales. Every chart title/metadata should retain its compact-run qualification. Do not use its counts as default-run presentation figures. There is no existing GUI dashboard or screenshot in the repository, so no software screenshot is claimed.

## Limitations

No fresh 168-test run, complete default simulation run, benchmark, statistical sensitivity study, empirical validation, or geospatial data processing was performed for this material package. Use the recorded result exactly as such.
