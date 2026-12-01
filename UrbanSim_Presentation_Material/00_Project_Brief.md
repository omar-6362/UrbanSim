# UrbanSim presentation brief

## Purpose

This package is source material for a 30-slide presentation introducing UrbanSim: its motivation, implemented synthetic urban-economy core, accounting and simulation design, M3 extensions, validation evidence, limitations, and future direction. It is not a forecast, empirical study of Bengaluru, or claim that the broader platform vision is implemented.

## Audience and central message

Audience: a technically curious reader who has not seen the repository. Explain the model as a transparent, reproducible agent-based economy whose monetary events are audited in a double-entry Ledger and whose physical stocks are tracked separately. The core achievement is a working M0–M3 synthetic simulation foundation; geography and adaptive ML are future work.

## Status discipline

- **Completed:** M0–M3, as the project status supplied for this package. M2 contains the minimal twelve-month economy. M3 adds banking, government, domestic dynamic prices, external trade and a deliberately lightweight shock mechanism.
- **Recorded validation:** the M3 completion result is 168 passing tests. Present this as the recorded completion result, not as a newly executed run in preparing this package.
- **M4:** planned/current next milestone, with geospatial integration as the next development direction.
- **M5–M7:** planned, but detailed milestone titles and acceptance criteria could not be verified in the repository documents inspected. Do not fill the gap with invented scope.
- The economy is synthetic. Configured assumptions are not calibrated Bengaluru observations.

## Presentation thesis

UrbanSim makes interacting household, worker, firm, bank, government and external-sector records explicit; executes monthly decisions and events deterministically; and checks monetary and physical consistency. The implementation favors auditability and a small demonstrable model over unsupported empirical claims.

## Suggested pacing

1–5: motivation, model concept, scope and status. 6–10: architecture, entities, Ledger and event atomicity. 11–19: M2 economy plus M3 institutions and prices. 20–23: trade, shocks, integration and reproducibility. 24–26: validation and limitations. 27–30: roadmap, next work and takeaway.

## Visual package

Mermaid source diagrams and the slide-to-asset index are under `Diagrams_and_Visuals/`. A reproducible chart is generated from a small actual simulation run; it is labeled as a compact synthetic demonstration, not the default 100-person/10-firm acceptance run. No UI screenshot exists in the repository because the project is a Python package without a graphical application. Future geography assets are identified but not fabricated.
