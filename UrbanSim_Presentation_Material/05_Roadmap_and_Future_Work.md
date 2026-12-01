# Roadmap and future work

## Roadmap accuracy note

The project owner states that M0–M3 are complete, M4 is the planned/current next milestone, and M5–M7 are planned. The repository contains M1–M3 specification/planning material but no authoritative, detailed M0–M7 roadmap mapping. Therefore, only known statuses and themes are stated below. Do not promote the project overview's aspirational architecture into milestone commitments.

| Milestone | Status for presentation | Verifiable scope |
|---|---|---|
| M0 | Complete (owner-provided status) | Exact title/acceptance scope not present in inspected docs. Describe only as project foundation if needed and label exact scope unverified. |
| M1 | Complete | Economic/system specification and baseline contracts; `docs/M1_SPECIFICATION.md`. M1 is a specification milestone, not all specified subsystems implemented. |
| M2 | Complete | Integer-paise Ledger, deterministic scheduler, synthetic minimal economy and 12-month metrics; `docs/M2_MINIMAL_ECONOMY.md`. |
| M3 | Complete | Semi-open economy: banking, government, dynamic prices, external trade and lightweight economic shocks; `docs/M3_SPECIFICATION.md`. Synthetic, not Bengaluru-calibrated. Recorded acceptance: 168 tests passed. |
| M4 | Planned/current next | Geospatial integration is the next development direction. M1 §18/§30 and project overview discuss geography and candidate data; detailed M4 acceptance criteria should follow the approved milestone plan. |
| M5 | Planned | Exact mapping/title and acceptance scope not found. Project overview lists ML/analytics/adaptive behavior as future platform vision, but does not assign it to M5. |
| M6 | Planned | Exact mapping/title and acceptance scope not found. |
| M7 | Planned | Exact mapping/title and acceptance scope not found. |

## M4 planning themes

The M1 specification describes future spatial entities, boundary choices, location, transport/accessibility and resource constraints. Candidate sources to evaluate include IISc Bengaluru Urban Information System, OpenCity, OpenStreetMap, Census of India, RBI DBIE and World Bank data (`M1_SPECIFICATION.md` §30). The document calls them candidates: the repository does not establish that datasets were acquired, licensed, cleaned, versioned or validated. M4 should define geographic boundary/version, source licensing and provenance, coordinate systems, linkage between agents/firms and locations, and tests before spatial results are presented as facts.

## Future vision kept separate

The project overview describes ML anomaly analysis, bounded agent-specific parameter adaptation, scenario comparisons, interfaces and visualization. AGENTS.md also sets governance constraints: ML may influence authorized parameters but cannot directly select actions, allocate resources or edit the Ledger. These are project-level future capabilities; the current materials do not assign them to M5, M6 or M7. Use the authoritative roadmap before assigning them to a milestone.

## Decision and information gap

Before creating a committed roadmap slide for M5–M7, obtain the existing approved M0–M7 roadmap or ask the project owner to confirm titles/scope. This material intentionally preserves the gap rather than inventing three milestone definitions.
